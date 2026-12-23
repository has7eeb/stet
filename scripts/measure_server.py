"""Measures speed and memory in the real container, with the same limits as the planned hosting: 1 processor and 2 GB.

docker build -t stet .
uv run python scripts/measure_server.py --save docs/results/phase-2-server.json

With --checked the server also writes and checks answers. The writing model is a pretend one that replies at once
(scripts/pretend_writer.py), so nothing is paid and its time is missing from the figures. The check is the real one.

docker build --build-arg LOCAL_CHECK=yes -t stet:local-check .
uv run python scripts/measure_server.py --checked --save docs/results/phase-3-server.json

The database runs on the same computer, so a hosted database will add travel time to these figures.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import psycopg

from stet.evaluate.local import without_daily_limit
from stet.evaluate.questions import Question, read_questions
from stet.evaluate.results import ROOT, destination, write
from stet.evaluate.scores import percentile
from stet.settings import settings

NAME, ADDRESS = "stet-measure", "http://127.0.0.1:8091"
CHECKED = ["-v", f"{ROOT / 'scripts/pretend_writer.py'}:/app/extra/pretend_writer.py:ro", "-e", "PYTHONPATH=/app/extra",
           "-e", "STET_ANTHROPIC_KEY=pretend", "-e", "STET_SECOND_CHECK=local"]  # fmt: skip
# Inside the container. From outside, only this computer reaches the port.
PRETEND = "uvicorn --factory pretend_writer:start --host 0.0.0.0 --port 8080"


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout.strip()


def ask(q: Question) -> tuple[int, dict]:
    body = json.dumps({"person": q.who, "workspace": q.workspace, "question": q.ask}).encode()
    request = urllib.request.Request(  # noqa: S310
        f"{ADDRESS}/api/ask", body, {"content-type": "application/json"}, method="POST"
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=60) as reply:  # noqa: S310
        answer = json.load(reply)
    return round((time.perf_counter() - start) * 1000), answer


def ready(start: float, within: float = 60) -> float:
    while time.perf_counter() - start < within:
        try:
            with urllib.request.urlopen(f"{ADDRESS}/api/health", timeout=2):  # noqa: S310
                return round(time.perf_counter() - start, 1)
        except OSError:
            time.sleep(0.1)
    raise SystemExit(docker("logs", NAME))


def times(ms: list[int]) -> dict[str, int]:
    return {"median": percentile(ms, 0.5), "95th percentile": percentile(ms, 0.95), "slowest": max(ms)}


def main(*args: str) -> None:
    checked = args[:1] == ("--checked",)
    path = destination(args[1:] if checked else args)
    image = "stet:local-check" if checked else "stet"
    urls = settings()
    if not (urls.owner_url and urls.app_url):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    inside = (
        urls.app_url.get_secret_value()
        .replace("127.0.0.1", "host.docker.internal")
        .replace("localhost", "host.docker.internal")
    )
    questions = read_questions(ROOT / "data/questions/practice.yaml")
    # The address goes in through the environment of this process, so it is not shown in the list of running programs
    launched = time.perf_counter()
    subprocess.run(
        ["docker", "run", "-d", "--rm", "--name", NAME, "--cpus", "1", "--memory", "2g", "--read-only",
         "--add-host", "host.docker.internal:host-gateway", "-p", "127.0.0.1:8091:8080", "-e", "STET_APP_URL",
         *(CHECKED if checked else []), image, *(PRETEND.split() if checked else [])],
        env={**os.environ, "STET_APP_URL": inside}, check=True, capture_output=True,
    )  # fmt: skip
    try:
        with (
            psycopg.connect(urls.owner_url.get_secret_value(), autocommit=True) as owner,
            without_daily_limit(owner),
        ):
            start = ready(launched)
            idle = int(docker("exec", NAME, "cat", "/sys/fs/cgroup/memory.current"))
            owner.execute("DELETE FROM stet.answers")
            alone = [ask(q) for q in questions]
            # A saved answer needs no check, so it would look too fast
            owner.execute("DELETE FROM stet.answers")
            with ThreadPoolExecutor(4) as four:
                together = [ms for ms, _ in four.map(ask, questions[:20])]
            owner.execute("DELETE FROM stet.answers")
            first, *rest = [ms for ms, _ in alone]
            held = docker("exec", NAME, "cat", "/sys/fs/cgroup/memory.stat")
            peak = int(docker("exec", NAME, "cat", "/sys/fs/cgroup/memory.peak"))
    finally:
        docker("stop", NAME)
    result = {
        "container": {
            "processors": 1,
            "memory limit MB": 2048,
            "image MB": round(int(docker("image", "inspect", image, "--format", "{{.Size}}")) / 1e6),
        },
        "answers with a second check": sum(a["second_check"] == "done" for _, a in alone),
        "sentences checked": sum(len(a["lines"]) + sum(a["removed"].values()) for _, a in alone),
        "seconds until it answers after a start": start,
        "memory MB": {
            "after start": round(idle / 1e6),
            "highest": round(peak / 1e6),
            "at the end, without files that can be read again": round(int(held.split()[1]) / 1e6),
        },
        "milliseconds, first question": first,
        "milliseconds, one question at a time": times(rest),
        "milliseconds, four people at once": times(together),
    }
    write(result, path)


if __name__ == "__main__":
    main(*sys.argv[1:])
