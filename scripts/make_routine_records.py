"""Writes the routine records of the invented company: site reports, supplier records and meeting notes.

They look alike and differ only in names and numbers. That makes them a fair test: a search that only
understands the general subject will pick the wrong one. The random seed is fixed, so the files never change.
    uv run python scripts/make_routine_records.py
"""

import random
from datetime import date, timedelta
from pathlib import Path

import yaml

OUT = Path(__file__).resolve().parents[1] / "data/halvenstow/bids/routine"
MONTHS = ["April", "May", "June", "July", "August", "September", "October", "November"]
SITES = {
    "Harbour Offices": (
        "4 hours",
        ["Lift 2 stopped twice", "A roof leak above the fifth floor", "The main boiler lost pressure"],
    ),
    "Eastgate College": (
        "2 hours",
        ["A blocked drain in the sports hall", "Broken heating in block C", "A faulty fire door"],
    ),
    "Riverside Hospital": (
        "1 hour",
        ["Two cleaning machines failed", "A shortage of night cleaners", "A flood in the laundry"],
    ),
    "Northfield Airport": (
        "1 hour",
        ["Slow spill response in the arrivals hall", "Late badge checks", "A broken floor scrubber"],
    ),
}
SUPPLIERS = {
    "Kestrel Lifts": "lift repairs",
    "Brightwater Plumbing": "plumbing",
    "Oakhurst Security": "security guards",
    "Fenbrick Electrical": "electrical work",
    "Caldrow Roofing": "roof repairs",
    "Tarn Window Cleaning": "window cleaning",
    "Ashdown Fire Safety": "fire alarm testing",
    "Merebrook Drainage": "drain clearing",
    "Lowther Glazing": "glass repairs",
    "Swale Pest Control": "pest control",
    "Linden Grounds Care": "grass and hedge cutting",
    "Harkenby Flooring": "floor repairs",
    "Penrith Boilers": "boiler servicing",
    "Dunmore Scaffolding": "scaffolding",
    "Wellandine Waste": "waste collection",
    "Ridley Painters": "painting",
    "Arden Locksmiths": "locks and keys",
    "Severn Water Testing": "water safety tests",
    "Copperfold Joinery": "doors and joinery",
    "Skarrow Signs": "signs",
    "Blythe Uniforms": "uniforms",
    "Hartsby Plant Hire": "hired equipment",
    "Cromer Cleaning Supplies": "cleaning materials",
    "Tees Air Systems": "air conditioning",
}


def save(name: str, title: str, published: date, body: str, **extra: str) -> None:
    meta = {
        "key": name,
        "title": title,
        "source": "site-records",
        "access_group": "staff",
        "owner": "Jo Ellis",
        "format": "docx",
        "version": "Record",
        "published_on": published.isoformat(),
        **extra,
    }
    text = f"---\n{yaml.safe_dump(meta, sort_keys=False, allow_unicode=True)}---\n{body.strip()}\n"
    (OUT / f"{name}.md").write_text(text, "utf-8", newline="\n")


def site_reports(rng: random.Random) -> None:
    for site, (target, problems) in SITES.items():
        for n, month in enumerate(MONTHS, start=4):
            urgent, late = rng.randint(18, 64), rng.randint(0, 5)
            save(
                f"site-report-{site.split()[0].lower()}-2026-{n:02}",
                f"Site report: {site}, {month} 2026",
                date(2026, n + 1, rng.randint(2, 6)),
                f"""# Urgent repairs
We had {urgent} urgent calls in {month} 2026. We reached {urgent - late} of them within {target}, which is {100 * (urgent - late) / urgent:.0f}%.
# Other work
We finished {rng.randint(60, 240)} other jobs. {rng.randint(3, 28)} jobs were still open at the end of the month.
# Main problem
{rng.choice(problems)}. This cost about £{rng.randint(4, 48) * 100:,} to put right.
# People
{rng.randint(2, 19)} working days were lost to sickness. {rng.choice(["Nobody was hurt.", "One near miss was reported.", "One person had a minor injury."])}""",
            )


def supplier_records(rng: random.Random) -> None:
    for n, (name, work) in enumerate(SUPPLIERS.items(), start=1):
        checked = date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))
        small, light = (
            rng.random() < 0.5,
            work in ("window cleaning", "uniforms", "signs", "cleaning materials"),
        )
        save(
            f"supplier-{name.lower().replace(' ', '-')}",
            f"Supplier record: {name}",
            checked,
            f"""# Approval
{name} is approved for {work}. Approval number: HS-{1400 + n * 7}.
Last check: {checked.day} {checked:%B %Y}. Next check: {checked.day} {checked:%B} 2027.
# Insurance
Public liability cover: £{5 if light else 10} million. The policy ends on {rng.randint(1, 28)} {rng.choice(MONTHS)} 2027.
# Payment
Payment terms: {30 if small else 60} days. {"This is a small supplier with fewer than 50 employees." if small else "Standard terms apply."}
# Score
Quality score at the last review: {rng.randint(62, 97)} out of 100.""",
            owner="Tom Adeyemi",
        )


def review_notes(rng: random.Random) -> None:
    for site in SITES:
        for quarter, month, held in (("April to June", 7, 14), ("July to September", 10, 13)):
            save(
                f"review-{site.split()[0].lower()}-{month}",
                f"Customer review: {site}, {quarter} 2026",
                date(2026, month, held),
                f"""# Score
The customer gave us {rng.randint(6, 9)} out of 10 for {quarter} 2026.
# What the customer said
{rng.choice(["Repairs are quick, but updates are slow.", "The team is polite and tidy.", "Too many repeat visits for the same fault."])}
# Actions
{rng.choice(["Send a weekly list of open jobs.", "Show arrival times in the customer portal.", "Hold a joint walk round each month."])} Owner: {rng.choice(["Jo Ellis", "Dan Foster", "Sam Carter"])}. Due by {rng.randint(2, 27)} {"August" if month == 7 else "November"} 2026.
Contract money held back this quarter: £{rng.choice([0, 0, 1200, 2450, 3800]):,}.""",
            )


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    generator = random.Random(20261222)  # noqa: S311 - invented records, not security
    site_reports(generator)
    supplier_records(generator)
    review_notes(generator)
    print(len(list(OUT.glob("*.md"))), "records")
