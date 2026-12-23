"""Measures speed and memory in the real container, with the same limits as the planned hosting: 1 processor and 2 GB.

docker build -t stet .
uv run python scripts/measure_server.py --save docs/results/phase-2-server.json

The database runs on the same computer, so a hosted database will add travel time to these figures.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from stet.evaluate.local import without_daily_limit
from stet.evaluate.questions import Question, read_questions
from stet.evaluate.scores import percentile
from stet.settings import settings

ROOT = Path(__file__).resolve().parents[1]
NAME, ADDRESS = "stet-measure", "http://127.0.0.1:8091"


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout.strip()


def ask(q: Question) -> int:
    body = json.dumps({"person": q.who, "workspace": q.workspace, "question": q.ask}).encode()
    request = urllib.request.Request(  # noqa: S310
        f"{ADDRESS}/api/ask", body, {"content-type": "application/json"}, method="POST"
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=60) as reply:  # noqa: S310
        json.load(reply)
    return round((time.perf_counter() - start) * 1000)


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
         "--add-host", "host.docker.internal:host-gateway", "-p", "127.0.0.1:8091:8080", "-e", "STET_APP_URL", "stet"],
        env={**os.environ, "STET_APP_URL": inside}, check=True, capture_output=True,
    )  # fmt: skip
    try:
        with (
            psycopg.connect(urls.owner_url.get_secret_value(), autocommit=True) as owner,
            without_daily_limit(owner),
        ):
            start = ready(launched)
            idle = int(docker("exec", NAME, "cat", "/sys/fs/cgroup/memory.current"))
            first, *rest = [ask(q) for q in questions]
            with ThreadPoolExecutor(4) as four:
                together = list(four.map(ask, questions[:20]))
            peak = int(docker("exec", NAME, "cat", "/sys/fs/cgroup/memory.peak"))
    finally:
        docker("stop", NAME)
    result = {
        "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
        "container": {
            "processors": 1,
            "memory limit MB": 2048,
            "image MB": round(int(docker("image", "inspect", "stet", "--format", "{{.Size}}")) / 1e6),
        },
        "seconds until it answers after a start": start,
        "memory MB": {"after start": round(idle / 1e6), "highest": round(peak / 1e6)},
        "milliseconds, first question": first,
        "milliseconds, one question at a time": times(rest),
        "milliseconds, four people at once": times(together),
    }
    text = json.dumps(result, indent=1)
    print(text)
    if args[:1] == ("--save",):
        Path(args[1]).write_text(text + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
