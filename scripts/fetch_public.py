"""Downloads the public documents and saves them as a compact snapshot for each workspace.

All of it is published under the Open Government Licence v3.0. Pages are kept in `cache/`, so add `--again` to refresh them:
    uv run python scripts/fetch_public.py --again
"""

import gzip
import hashlib
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from stet.ingest.model import Block, Document, Version
from stet.ingest.readers import read_html, read_pdf

ROOT = Path(__file__).resolve().parents[1]
OUT, CACHE = ROOT / "data/public", ROOT / "cache/public"
LICENCE = "Open Government Licence v3.0"
GOVUK = "https://www.gov.uk"
TENDERS = "https://www.find-tender.service.gov.uk"

# What the publisher's own list headings mean. A heading that is not here gives no status.
STATUS: dict[str, Literal["current", "out of date"]] = {
    "Out of date procurement policy notes": "out of date",
    "Procurement Act 2023 PPNs": "current",
}
STAFF_GUIDES = [
    "holiday-entitlement-rights",
    "employers-sick-pay",
    "maternity-pay-leave",
    "flexible-working",
    "national-minimum-wage-rates",
    "redundancy-your-rights",
    "dismissal",
    "employers-paternity-pay-leave",
    "raise-grievance-at-work",
    "parental-leave",
    "employers-maternity-pay-leave",
    "maximum-weekly-working-hours",
    "statutory-sick-pay",
    "rest-breaks-work",
    "dismiss-staff",
    "disciplinary-procedures-and-action-at-work",
    "carers-leave",
    "workplace-pensions",
    "time-off-for-dependants",
    "handing-in-your-notice",
]
# Building, cleaning, grounds, catering and security services: the work the demonstration company bids for.
TENDER_CODES = ("7031", "7033", "7993", "9091", "9092", "5070", "5080", "7731", "7971", "5552")
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<![\w/.,£-])\+(?!44)\d{1,3}(?:[\s().-]*\d){7,12}(?![\w/]|[.,]\d)|"
    r"(?<![\w/.,£-])(?:(?:\+|00)44[\s().-]*(?:\(?0\)?)?|\(?0)[\s().-]*\d(?:[\s().-]*\d){8,9}(?![\w/]|[.,]\d)"
)


used: dict[Path, float] = {}


def get(url: str) -> bytes:
    """Fetch once, then reuse the local copy. With --again, every page is fetched anew."""
    path = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if not path.exists() or ("--again" in sys.argv and path not in used):
        request = urllib.request.Request(url, headers={"User-Agent": "stet-demo/0.2"})  # noqa: S310
        with urllib.request.urlopen(request, timeout=40) as reply:  # noqa: S310
            data = reply.read()
        path.write_bytes(data)
    used[path] = path.stat().st_mtime
    return path.read_bytes()


def content(path: str) -> dict:
    return json.loads(get(f"{GOVUK}/api/content{path}"))


def tidy(text: str) -> str:
    return " ".join(text.split())


def without_contacts(text: str) -> str:
    """Remove every email address and phone number. Answers never need them, and some belong to named people."""
    return PHONE.sub("[phone removed]", EMAIL.sub("[email removed]", text))


def clean[T](value: T) -> T:
    """Apply `without_contacts` to every piece of text in a document, headings and titles included."""
    if isinstance(value, dict):
        return {k: v if k in ("url", "key") else clean(v) for k, v in value.items()}  # pyright: ignore[reportReturnType]
    if isinstance(value, list):
        return [clean(v) for v in value]  # pyright: ignore[reportReturnType]
    return without_contacts(value) if isinstance(value, str) else value  # pyright: ignore[reportReturnType]


def day(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


def under(title: str, blocks: list[Block]) -> list[Block]:
    return [b.model_copy(update={"heading": f"{title} > {b.heading}".removesuffix(" > ")}) for b in blocks]


def wanted(page: dict) -> tuple[list[dict], list[dict]]:
    """The web version is cleaner, so PDFs are read only when there is no web version."""
    attachments = page["details"].get("attachments", [])
    web = [a for a in attachments if a.get("attachment_type") == "html"]
    return web, [] if web else [a for a in attachments if a.get("content_type") == "application/pdf"]


def policy_note(path: str, group: str) -> tuple[Document | None, dict]:
    page = content(path)
    web, pdf = wanted(page)
    blocks = [Block(heading="Summary", text=tidy(page["description"]))] if page.get("description") else []
    for a in web:
        blocks += under(tidy(a["title"]), read_html(content(a["url"])["details"]["body"]))
    for a in pdf:
        blocks += under(tidy(a["title"]), read_pdf(get(a["url"])))
    used = [a["url"] for a in web + pdf]
    about = {
        "skipped": [a["url"] for a in page["details"].get("attachments", []) if a.get("url") not in used]
    }
    if not used:
        return None, about
    version = Version(
        label="Published version",
        published_on=day(page.get("first_published_at")),
        file_changed_on=day(page.get("public_updated_at")),
        publisher_status=STATUS.get(group),
        publisher_note=f"Listed by GOV.UK under: {group}",
        blocks=blocks,
    )
    return document("govuk-procurement", path, page["title"], version), about


def document(source: str, path: str, title: str, version: Version) -> Document:
    return Document(
        key=f"{source}/{path.rstrip('/').rsplit('/', 1)[-1]}",
        title=tidy(title),
        source=source,
        access_group="hr-everyone" if source == "govuk-employment" else "everyone",
        owner="GOV.UK" if source != "find-a-tender" else "Find a Tender",
        url=path if path.startswith("http") else GOVUK + path,
        licence=LICENCE,
        versions=[version],
    )


def act_guides() -> list[Document]:
    """Each phase page holds many guides. Every guide becomes its own document."""
    pages = content("/government/collections/procurement-act-2023-guidance-documents")["links"]["documents"]
    found = {}
    for page in pages:
        for a in content(page["base_path"])["details"]["attachments"]:
            if a.get("attachment_type") == "html":
                found[a["url"]] = a
    docs = []
    for url in found:
        page = content(url)
        stamp = day(page["details"].get("public_timestamp") or page.get("public_updated_at"))
        version = Version(
            label="Published version",
            file_changed_on=stamp,
            publisher_status="current",
            publisher_note="Listed by GOV.UK under: Procurement Act 2023 guidance documents",
            blocks=read_html(page["details"]["body"]),
        )
        docs.append(document("govuk-procurement", url, page["title"], version))
    return docs


def staff_guide(slug: str) -> Document:
    page = content("/" + slug)
    parts = page["details"].get("parts") or [{"title": "Summary", "body": page["details"]["body"]}]
    blocks: list[Block] = []
    for part in parts:
        body = part["body"]
        html = (
            body
            if isinstance(body, str)
            else next(b["content"] for b in body if b["content_type"] == "text/html")
        )
        blocks += under(tidy(part["title"]), read_html(html))
    version = Version(
        label="Published version",
        published_on=day(page.get("first_published_at")),
        file_changed_on=day(page.get("public_updated_at")),
        publisher_status="current",
        publisher_note="Live on GOV.UK when it was fetched",
        blocks=blocks,
    )
    return document("govuk-employment", "/" + slug, page["title"], version)


def tender(release: dict) -> Document | None:
    t = release["tender"]
    if not t.get("description") or not (t.get("lots") or t.get("value")):
        return None

    def money(v: dict | None) -> str | None:
        return (
            f"£{v['amount']:,.0f} excluding VAT"
            if v and v.get("amount") and v.get("currency") == "GBP"
            else None
        )

    lines: list[tuple[str, str | None]] = [
        ("Overview", f"Buyer: {release['buyer']['name']}"),
        ("Overview", t["description"]),
        ("Value", f"Estimated value: {money(t.get('value'))}" if money(t.get("value")) else None),
        ("Dates", f"Closing date for tenders: {(t.get('tenderPeriod') or {}).get('endDate', '')[:10]}"),
        ("Dates", f"Notice published: {release['date'][:10]}"),
    ]
    for lot in t.get("lots", []):
        name = f"Lots > {lot.get('title') or 'Lot ' + str(lot['id'])}"
        lines.append((name, lot.get("description")))
        lines.append((name, f"Lot value: {money(lot.get('value'))}" if money(lot.get("value")) else None))
        for c in (lot.get("awardCriteria") or {}).get("criteria", []):
            lines.append(
                (name, f"Award criterion: {c.get('name') or c.get('type')}. {c.get('description') or ''}")
            )
    blocks = [Block(heading=h, text=tidy(x)) for h, x in lines if x and tidy(x) and not x.endswith(": ")]
    version = Version(label="Notice", published_on=day(release["date"]), blocks=blocks)
    return document("find-a-tender", f"{TENDERS}/Notice/{release['id']}", t["title"], version)


def tenders(limit: int = 60) -> list[Document]:
    start, windows = date(2026, 7, 1), []
    for n in range(56):
        a, b = start + timedelta(days=3 * n), start + timedelta(days=3 * n + 3)
        windows.append(
            f"{TENDERS}/api/1.0/ocdsReleasePackages?stages=tender&limit=100&updatedFrom={a}T00:00:00&updatedTo={b}T00:00:00"
        )
    with ThreadPoolExecutor(6) as pool:
        packages = [json.loads(p) for p in pool.map(get, windows)]
    releases = {}
    for release in (r for p in packages for r in p["releases"]):
        if str(release["tender"].get("classification", {}).get("id", "")).startswith(TENDER_CODES):
            releases[release["ocid"]] = release  # keep the latest notice for each contract
    docs = [d for _, r in sorted(releases.items()) if (d := tender(r))]
    return docs[:limit]


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    collection = content("/government/collections/procurement-policy-notes")
    paths = {d["content_id"]: d["base_path"] for d in collection["links"]["documents"]}
    notes = {}
    for group in collection["details"]["collection_groups"]:
        notes |= {paths[i]: group["title"] for i in group["documents"] if i in paths}
    with ThreadPoolExecutor(8) as pool:
        # Download in parallel, then read one at a time: the PDF library must not run in several threads.
        pages = list(pool.map(content, notes))
        list(pool.map(get, [a["url"] for p in pages for a in wanted(p)[1]]))
        results = [policy_note(*item) for item in notes.items()]
        docs = (
            [d for d, _ in results if d]
            + act_guides()
            + list(pool.map(staff_guide, STAFF_GUIDES))
            + tenders()
        )
    skipped = {
        path: about["skipped"] for path, (_, about) in zip(notes, results, strict=True) if about["skipped"]
    }

    lines = [
        json.dumps(clean(d.model_dump(mode="json", exclude_none=True)), ensure_ascii=False) for d in docs
    ]
    for workspace, wanted_here in (("bids", False), ("hr", True)):
        chosen = [
            x for d, x in zip(docs, lines, strict=True) if (d.source == "govuk-employment") == wanted_here
        ]
        with (
            (OUT / f"{workspace}.jsonl.gz").open("wb") as f,
            gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as z,
        ):
            z.write("\n".join(chosen).encode())
    manifest = {
        # The oldest page that was used, so a run from local copies never looks fresh
        "fetched_on": datetime.fromtimestamp(min(used.values()), UTC).date().isoformat(),
        "licence": LICENCE,
        "changes_made": "Page furniture removed. Email addresses and phone numbers removed.",
        "documents": [
            {
                "key": d.key,
                "title": without_contacts(d.title),
                "url": d.url,
                "sha256": hashlib.sha256(x.encode()).hexdigest(),
            }
            for d, x in zip(docs, lines, strict=True)
        ],
        "files_not_read": skipped,
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n"
    )
    print(f"{len(docs)} documents, {sum(len(x) for x in lines) / 1e6:.1f} MB of text")


if __name__ == "__main__":
    main()
