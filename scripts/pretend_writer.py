"""Starts the real server with a pretend writing model, so the check of its sentences can be timed without paying.

scripts/measure_server.py --checked puts this file into the container. It repeats one sentence from each of the first
three passages, so every sentence reaches the second check.
"""

import json

from stet.answer.draft import Draft, Quote, Statement
from stet.answer.gateway import FULL, Reply
from stet.answer.sentences import sentences
from stet.api import server


class Repeats:
    name = "repeats its sources"

    def __init__(self, *_: object) -> None: ...

    def write(self, question_id, instructions, prompt, shape, bounds=FULL) -> Reply:
        statements = []
        for p in json.loads(prompt)["passages"][:3]:
            whole = [p["text"][a:b] for a, b in sentences(p["text"])]
            longest = max(whole, key=len)[:600]
            statements.append(Statement(text=longest, quotes=[Quote(passage=p["passage"], words=longest)]))
        return Reply(Draft(covers="all", statements=statements))


def start():
    server.Claude = Repeats  # pyright: ignore[reportAttributeAccessIssue]
    return server.start()
