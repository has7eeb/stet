"""The web address of Stet: a small JSON API and the page that uses it.

There is no real sign-in. The visitor picks one of the demo people, and the server looks up what that person may
read. The browser can never send a role or an access group.
"""

import hashlib
import hmac
import logging
import secrets
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import Connection, OperationalError
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field

from stet.answer.applies import standing, why
from stet.answer.ask import Answer, Ask, TooManyQuestions
from stet.dates import Status
from stet.db.session import user_session
from stet.search.find import details

log = logging.getLogger(__name__)
NOTICE = "Signing in is simulated. These people are invented, and anyone can choose any of them."
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    # The preview is private and must not appear in search engines
    "X-Robots-Tag": "noindex",
}
MAX_BODY_BYTES = 4_000
Key = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[a-z0-9-]+$")]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    person: Key
    workspace: Key
    question: str = Field(min_length=3, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")
    # The day that the question is about, when it is not today and the question does not name it
    on: date | None = Field(default=None, ge=date(1900, 1, 1), le=date(2100, 12, 31))


class WorkspaceName(BaseModel):
    key: str
    name: str


class Person(BaseModel):
    key: str
    name: str
    role: str
    workspaces: list[WorkspaceName]


class People(BaseModel):
    notice: str
    people: list[Person]


class SourceSummary(BaseModel):
    name: str
    kind: str
    authority: int
    documents: int
    checked_at: datetime | None


class PassageText(BaseModel):
    place: int
    heading: str
    page: int | None
    text: str


class VersionText(BaseModel):
    label: str
    status: Status
    reason: str
    published_on: date | None
    file_changed_on: date | None
    valid_from: date | None
    valid_to: date | None
    publisher_note: str | None
    passages: list[PassageText]


class DocumentText(BaseModel):
    key: str
    title: str
    source_name: str
    owner: str | None
    url: str | None
    licence: str | None
    synthetic: bool
    versions: list[VersionText]


class Missing(HTTPException):
    """The same reply whether something does not exist or the person may not know that it does."""

    def __init__(self) -> None:
        super().__init__(404, "Not found")


def visitor_code(request: Request, secret: bytes, proxies: int, day: date) -> str:
    """A code for counting questions. It changes every day and cannot be turned back into an address."""
    address = request.client.host if request.client else ""
    if proxies:
        # Each proxy adds the address it saw at the end. Anything before that was sent by the visitor and may be false.
        chain = [
            a.strip() for a in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if a.strip()
        ]
        address = chain[-proxies] if len(chain) >= proxies else address
    try:
        parsed = ip_address(address)
        # An old address can also be written inside a new one
        parsed = getattr(parsed, "ipv4_mapped", None) or parsed
        # One home usually has a whole block of version 6 addresses
        address = str(ip_network(f"{parsed}/64", strict=False)) if parsed.version == 6 else str(parsed)
    except ValueError:
        address = "unknown"
    return hmac.new(secret, f"{day}|{address}".encode(), hashlib.sha256).hexdigest()[:20]


def create_app(
    pool: ConnectionPool[Connection],
    ask: Ask,
    *,
    proxies: int = 0,
    secret: bytes | None = None,
    site: Path | None = None,
    today: Callable[[], date] = lambda: datetime.now(UTC).date(),
) -> FastAPI:
    app = FastAPI(title="Stet", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    code_secret = secret or secrets.token_bytes(32)

    @app.middleware("http")
    async def protect(request: Request, call_next) -> Response:
        size = request.headers.get("content-length", "0")
        if request.method == "POST" and (
            "transfer-encoding" in request.headers or not size.isdigit() or int(size) > MAX_BODY_BYTES
        ):
            response: Response = JSONResponse({"detail": "The request is too long"}, 413)
        else:
            try:
                response = await call_next(request)
            except Exception:
                # Answered here, so that even a fault carries the safety headers and gives nothing away
                log.exception("a request failed")
                response = JSONResponse({"detail": "Something went wrong"}, 500)
        response.headers.update(HEADERS)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif request.url.path.startswith("/assets/") and response.status_code == 200:
            # The name of each of these files changes with its content
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

    @app.exception_handler(OperationalError)
    async def busy(_request: Request, _error: OperationalError) -> Response:
        """No free connection, a query that took too long, or a database that cannot be reached."""
        return JSONResponse({"detail": "Stet is busy. Please try again in a moment."}, 503)

    @app.exception_handler(RequestValidationError)
    async def wrong_form(_request: Request, _error: RequestValidationError) -> Response:
        """Does not repeat what was sent. Some of it may not even be possible to write back."""
        return JSONResponse({"detail": "The request is not in the right form"}, 422)

    def identify(person: str, workspace: str | None = None) -> tuple[int, int]:
        """Only demo people can be chosen. Real accounts would need real sign-in."""
        with pool.connection() as conn:
            user = conn.execute("SELECT id FROM stet.users WHERE key = %s AND is_demo", (person,)).fetchone()
        if not user:
            raise Missing
        if workspace is None:
            return user[0], 0
        with user_session(pool, user_id=user[0], workspace_id=0) as conn:
            place = conn.execute("SELECT id FROM stet.workspaces WHERE key = %s", (workspace,)).fetchone()
        if not place:
            raise Missing
        return user[0], place[0]

    @app.get("/api/health")
    def health() -> dict[str, str]:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/api/people")
    def people() -> People:
        with pool.connection() as conn:
            users = conn.execute(
                "SELECT id, key, display_name, role_label FROM stet.users WHERE is_demo ORDER BY id"
            ).fetchall()
        out = []
        for user_id, key, name, role in users:
            with user_session(pool, user_id=user_id, workspace_id=0) as conn:
                rows = conn.execute("SELECT key, name FROM stet.workspaces ORDER BY id").fetchall()
            workspaces = [WorkspaceName(key=k, name=n) for k, n in rows]
            out.append(Person(key=key, name=name, role=role, workspaces=workspaces))
        return People(notice=NOTICE, people=out)

    @app.get("/api/sources")
    def sources(person: Annotated[Key, Query()], workspace: Annotated[Key, Query()]) -> list[SourceSummary]:
        user_id, workspace_id = identify(person, workspace)
        with user_session(pool, user_id=user_id, workspace_id=workspace_id) as conn:
            rows = conn.execute(
                "SELECT s.name, s.kind, s.authority, count(*), s.last_checked_at FROM stet.sources s"
                " JOIN stet.documents d ON d.source_id = s.id GROUP BY s.id ORDER BY s.authority, s.name"
            ).fetchall()
        return [
            SourceSummary(name=n, kind=k, authority=a, documents=c, checked_at=t) for n, k, a, c, t in rows
        ]

    @app.post("/api/ask")
    def post_question(body: Question, request: Request) -> Answer:
        user_id, workspace_id = identify(body.person, body.workspace)
        visitor = visitor_code(request, code_secret, proxies, today())
        try:
            return ask(body.question, user_id=user_id, workspace_id=workspace_id, visitor=visitor, on=body.on)
        except TooManyQuestions:
            raise HTTPException(
                429, "The limit for today has been reached. Please try again tomorrow."
            ) from None

    @app.get("/api/documents/{key:path}")
    def document(
        key: Annotated[str, Field(max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")],
        person: Annotated[Key, Query()],
        workspace: Annotated[Key, Query()],
    ) -> DocumentText:
        user_id, workspace_id = identify(person, workspace)
        with (
            user_session(pool, user_id=user_id, workspace_id=workspace_id) as conn,
            conn.cursor(row_factory=dict_row) as cursor,
        ):
            rows = cursor.execute(
                "SELECT d.key, d.title, s.name AS source_name, d.owner, d.url, d.licence, d.synthetic, v.id, v.label,"
                " v.published_on, v.file_changed_on, v.valid_from, v.valid_to, v.publisher_note, p.id AS passage,"
                " p.ordinal, p.heading, p.page, p.body FROM stet.documents d"
                " JOIN stet.sources s ON s.id = d.source_id JOIN stet.document_versions v ON v.document_id = d.id"
                " JOIN stet.passages p ON p.version_id = v.id WHERE d.key = %s"
                " ORDER BY v.published_on DESC NULLS LAST, v.id DESC, p.ordinal",
                (key,),
            ).fetchall()
            grouped = defaultdict(list)
            for row in rows:
                grouped[row["id"]].append(row)
            # The same function as for an answer, so the reader never sees another standing here than there
            hits = {
                h.passage_id: h for h in details(conn, [group[0]["passage"] for group in grouped.values()])
            }
        versions, day = [], today()
        for group in grouped.values():
            v = group[0]
            if not (hit := hits.get(v["passage"])):
                continue  # a load replaced this version between the two queries
            versions.append(
                VersionText(
                    status=standing(hit, day, day),
                    reason=why(hit, day, day),
                    passages=[
                        PassageText(place=r["ordinal"], heading=r["heading"], page=r["page"], text=r["body"])
                        for r in group
                    ],
                    **{k: v[k] for k in VersionText.model_fields if k in v},
                )
            )
        if not versions:
            raise Missing
        return DocumentText(
            versions=versions, **{k: rows[0][k] for k in DocumentText.model_fields if k in rows[0]}
        )

    if site and site.is_dir():
        app.mount("/", StaticFiles(directory=site, html=True))
    return app
