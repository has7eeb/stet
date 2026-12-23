"""Starts the live service: uvicorn --factory stet.api.server:start"""

import os
from pathlib import Path

import anthropic
from fastapi import FastAPI
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.answer.ask import Ask
from stet.answer.gateway import Claude
from stet.answer.second import LocalCheck, PaidCheck
from stet.api.app import create_app
from stet.db.session import check_login
from stet.models.local import Embedder, Entailment, Reranker
from stet.search.find import Search, check_model
from stet.settings import settings


def start() -> FastAPI:
    config = settings()
    if not config.app_url:
        raise SystemExit("Set STET_APP_URL first. See .env.example.")
    if config.anthropic_key and config.proxies > 0 and not config.visitor_secret:
        # Without it every start of the server, and every second server, would count each visitor from zero again
        raise SystemExit(
            "Set STET_VISITOR_SECRET first. It keeps the daily limit of a visitor after a restart."
        )
    pool = ConnectionPool[Connection](
        config.app_url.get_secret_value(),
        min_size=0,
        max_size=4,
        # A hosted database sleeps when nobody uses it and closes its connections, so each one is tested first
        check=ConnectionPool.check_connection,
        max_idle=120,
        timeout=10,
        open=True,
    )
    embedder, reranker = Embedder(), Reranker()
    with pool.connection() as conn:
        check_login(conn)
        check_model(conn, embedder.name)
    writer = second = None
    if config.anthropic_key:
        # Both values are given, so the client never looks for another sign-in on this computer
        client = anthropic.Anthropic(api_key=config.anthropic_key.get_secret_value(), auth_token=None)
        writer = Claude(client, pool)
        if config.second_check == "local":
            try:
                second = LocalCheck(Entailment())
            except Exception as error:
                raise SystemExit(
                    f"The model that checks answers could not be loaded: {error}. Run scripts/shrink_model.py first."
                ) from error
        elif config.second_check == "paid":
            second = PaidCheck(writer)
    site = Path(os.environ.get("STET_SITE", Path(__file__).resolve().parents[3] / "web/dist"))
    secret = config.visitor_secret.get_secret_value().encode() if config.visitor_secret else None
    return create_app(
        pool,
        Ask(pool, Search(embedder, reranker), reranker, writer, second, config.investigations),
        proxies=config.proxies,
        secret=secret,
        site=site,
    )
