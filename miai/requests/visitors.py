# SPDX-License-Identifier: CPAL-1.0
#
# The contents of this file are subject to the Common Public Attribution License Version
# 1.0 (the “License”); you may not use this file except in compliance with the License.
# You may obtain a copy of the License at https://opensource.org/license/CPAL-1.0. The
# License is based on the Mozilla Public License Version 1.1 but Sections 14 and 15 have
# been added to cover use of software over a computer network and provide for limited
# attribution for the Original Developer. In addition, Exhibit A has been modified to be
# consistent with Exhibit B.
# Software distributed under the License is distributed on an “AS IS” basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
# The Original Code is Miai Riichi Viewer.
# The Initial Developer of the Original Code is nanomena.
# All portions of the code written by nanomena are Copyright (c) 2026 nanomena. All Rights
# Reserved.
"""Telling people from scripts, so the stats count people.

Every game server notes who asked for the work a record stands for: ``browser`` when the request's User-Agent is a
browser's (it starts with ``Mozilla/``), ``script`` for anything else, a library's name (``python-requests``,
``node``) or none at all. Room games note it per human seat when its socket says hello and write it into each match-log
record's seats; riichi writes it into each review's index line. The stats leave out what a script made. A script can
claim a browser's User-Agent, so this filters the honest ones; it is not a gate.

Room records written before the servers noted the client are labelled once, from the front box's nginx access log, in a
not-human file beside the match log (``matches.jsonl`` → ``matches.not-human.txt``): one room code per line, a space,
and why. A room is labelled only by what the log saw of that room itself, its sockets (``/ws/rooms/<code>``): never by a
name its players chose or by when it was played. A record the log did not see stays unlabelled; a review asked before
the client was noted has no request the log ties to it, so none is labelled.

    python -m miai.requests.visitors --match-log matches.jsonl < access.log > matches.not-human.txt
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple, Optional

BROWSER = "browser"
SCRIPT = "script"


def client_of(user_agent: Optional[str]) -> str:
    """``browser`` for a browser's User-Agent, ``script`` for anything else."""

    return BROWSER if user_agent is not None and user_agent.startswith("Mozilla/") else SCRIPT


def visitor_address(visitor: Optional[str]) -> str:
    """The hub nginx's overwritten X-Visitor header, or a direct local caller."""

    return "local" if visitor is None else visitor


def not_human_path(data: Path) -> Path:
    """Where the labels for ``data`` live: beside it, ``<stem>.not-human.txt``."""

    return data.with_name(f"{data.stem}.not-human.txt")


def read_not_human(data: Path) -> frozenset[str]:
    """The ids labelled not human for ``data``; none when it has no not-human file."""

    path = not_human_path(data)
    if not path.is_file():
        return frozenset()
    ids = [line.split(" ", 1)[0] for line in path.read_text(encoding = "utf-8").splitlines() if line.strip()]
    return frozenset(ids)


def seats_by_script(seats: object) -> bool:
    """Whether a match-log record's seats say a script played a human seat."""

    if not isinstance(seats, dict):
        return False
    return any(isinstance(seat, dict) and seat.get("kind") == "human" and seat.get("client") == SCRIPT
               for seat in seats.values())


# ---- labelling past records from the access log ------------------------------------------------------------------

# nginx's combined format: address - user [time] "request" status bytes "referer" "user agent"
_ACCESS = re.compile(r'^\S+ \S+ \S+ \[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) \S+ "[^"]*" "([^"]*)"')


class Hit(NamedTuple):
    at: float  # epoch seconds
    method: str
    path: str
    status: int
    client: str


def read_access(lines: Iterable[str]) -> Iterator[Hit]:
    """The access log's requests; a line in another format is skipped."""

    for line in lines:
        match = _ACCESS.match(line)
        if match is None:
            continue
        when, method, path, status, agent = match.groups()
        at = datetime.datetime.strptime(when, "%d/%b/%Y:%H:%M:%S %z").timestamp()
        yield Hit(at, method, path, int(status), client_of(None if agent == "-" else agent))


def label_rooms(records: list[dict], hits: Iterable[Hit]) -> dict[str, str]:
    """Room code → why, for the rooms in ``records`` a script played: the log saw the room's sockets, and none of them
    came from a browser. A room whose sockets the log did not see is not labelled."""

    sockets: dict[str, Counter] = defaultdict(Counter)
    for hit in hits:
        if hit.status == 101 and hit.path.startswith("/ws/rooms/"):
            sockets[hit.path.removeprefix("/ws/rooms/").split("?")[0].upper()][hit.client] += 1
    codes = {str(record.get("room_id", record.get("room"))) for record in records}
    return {code: f"sockets-without-a-browser:{sum(sockets[code].values())}"
            for code in codes if code in sockets and not sockets[code][BROWSER]}


def _main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog = "python -m miai.requests.visitors",
                                     description = "Label the rooms scripts played, from an nginx access log on stdin.")
    parser.add_argument("--match-log", required = True, type = Path)
    args = parser.parse_args(argv)
    lines = [line for line in args.match_log.read_text(encoding = "utf-8").splitlines() if line.strip()]
    data = [json.loads(line) for line in lines]
    labels = label_rooms(data, read_access(sys.stdin))
    for key, why in sorted(labels.items()):
        print(f"{key} {why}")
    print(f"{len(labels)} rooms labelled from {len(data)} records.", file = sys.stderr)


if __name__ == "__main__":
    _main()
