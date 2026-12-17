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
"""What one address may ask for in a day: every per-address allowance of the server, through one ledger.

Each address has one rolling day (24 hours) of what it asked for, each ask marked with its service. Both HTTP generations use
the same game database. Admission commits with its accepted job or command. The request log is for metrics.
Every allowance counts its own service in it. Log addresses become keyed identifiers after sixty days.

- Reviews: `REVIEWS` a day, whoever's games they are. A review is a game's seat and mode under the serving model, so a
  game's other seats and modes are reviews of their own; a simulation is a review too. Refused past them. Tables' own
  reviews, from the player's seat of a game played here, do not pass through this.
- Mahjong Soul links: `LINKS` reads a day. A read may take a call of the service's own Mahjong Soul account's day, so
  every read counts, the same link again too: a game Mahjong Soul does not serve is asked of it again each time.
- Editor analyses: another service, apart from the reviews and taking nothing from them: `EDITS` positions a day,
  refused past them.
- Problem reports: `REPORTS` a day.

An address whose day holds reviews of more than `BATCH_GAMES` games or more than `BATCH_REVIEWS` reviews is a batch
job's (`batched`): its reviews and simulations go at normal priority, one for every two of everyone else's when both
wait, and /stats counts them apart. A simulation is a game of its own in the day.

An address that asks for more than `BURST_REVIEWS` reviews within `BURST_WINDOW_SECONDS` is `bursting`: its reviews
and simulations go at normal priority until the burst window cools down. An address may hold at most
`MAX_QUEUED_PER_ADDRESS` queued reviews at high priority at once.

Asking again for a review or an editor analysis the address has asked for in its day stays as it was and takes
nothing more.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from miai.requests.visitors import BROWSER, SCRIPT
from miai.server.broker.messages import MessagePriority
from miai.server.database import Database
from miai.server.errors import PlayerError

REVIEWS = 200  # reviews an address may have asked for in a rolling day (owner, 2026-11-30)
LINKS = 20  # Mahjong Soul links an address may have read in a rolling day
EDITS = 400  # editor positions an address may have analysed in a rolling day (owner, 2026-11-30)
REPORTS = 3  # problem reports an address may send in a rolling day
BATCH_GAMES = 40  # more games than this asked by one address within 24 hours make it a batch job's (owner, 2026-11-30)
BATCH_REVIEWS = 60  # more reviews than this asked by one address within 24 hours make it a batch job's
BURST_REVIEWS = 8  # more reviews than this asked by one address within BURST_WINDOW_SECONDS go at normal priority
BURST_WINDOW_SECONDS = 600  # rolling window for burst priority downgrade (10 minutes)
MAX_QUEUED_PER_ADDRESS = 2  # concurrent queued reviews an address may hold at high priority
DAY_SECONDS = 86400


class Service(Enum):
    """What an ask in an address's day was for; each allowance counts its own."""

    REVIEW = "review"  # a game's review or a simulation
    EDIT = "edit"
    REPORT = "report"
    LINK = "link"  # a Mahjong Soul record read for the address, which spends a call of the service's own account


@dataclass(frozen = True)
class Asked:
    t: float
    service: Service
    id: str
    game: str

    def record(self) -> dict:
        return dict(t = self.t, service = self.service.value, id = self.id, game = self.game)


class Allowances:
    """The one ledger of what each address asked for in its rolling day, and every allowance read from it."""

    def __init__(self, database: Database, *, reviews: int = REVIEWS, edits: int = EDITS, reports: int = REPORTS, links: int = LINKS) -> None:
        self.reviews = reviews
        self.edits = edits
        self.reports = reports
        self.links = links
        self.database = database
        self.refused = 0
        with database.connection() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS address_allowances(
                address TEXT NOT NULL, service TEXT NOT NULL, id TEXT NOT NULL,
                game TEXT NOT NULL, admitted REAL NOT NULL,
                PRIMARY KEY(address, service, id))""")
            conn.execute("CREATE INDEX IF NOT EXISTS allowance_expiry ON address_allowances(admitted)")

    def asked(self, address: str) -> tuple[Asked, ...]:
        with self.database.connection() as conn:
            rows = conn.execute("""SELECT admitted, service, id, game FROM address_allowances
                WHERE address = ? AND admitted >= ? ORDER BY admitted, rowid""", (address, time.time() - DAY_SECONDS))
            return tuple(Asked(t, Service(service), id, game) for t, service, id, game in rows)

    @staticmethod
    def _has_capacity(conn: sqlite3.Connection, address: str, ask: Asked, limit: int) -> bool:
        conn.execute("DELETE FROM address_allowances WHERE admitted < ?", (ask.t - DAY_SECONDS,))
        count, = conn.execute("SELECT COUNT(*) FROM address_allowances WHERE address = ? AND service = ?",
                              (address, ask.service.value)).fetchone()
        return count < limit

    @staticmethod
    def _add(conn: sqlite3.Connection, address: str, ask: Asked) -> Asked:
        conn.execute("INSERT INTO address_allowances(address, service, id, game, admitted) VALUES (?, ?, ?, ?, ?)",
                     (address, ask.service.value, ask.id, ask.game, ask.t))
        return ask

    def read_link_in(self, conn: sqlite3.Connection, address: str, id: str, game: str) -> Asked:
        """Each new Mahjong Soul request spends one read, even for the same game."""
        ask = Asked(time.time(), Service.LINK, id, game)
        if not self._has_capacity(conn, address, ask, self.links):
            raise PlayerError("link_limit", f"{address} has used its day's Mahjong Soul links.")
        return self._add(conn, address, ask)

    def read_link(self, address: str, id: str, game: str) -> Asked:
        with self.database.write_transaction() as conn:
            return self.read_link_in(conn, address, id, game)

    def admit_in(self, conn: sqlite3.Connection, address: str, id: str, game: str, service: Service) -> Asked | None:
        """A review or editor job already in this address's rolling day spends no additional allowance."""
        if service is Service.REVIEW:
            limit, what = self.reviews, "reviews"
        elif service is Service.EDIT:
            limit, what = self.edits, "editor analyses"
        else:
            raise ValueError(f"{service} is not admitted as a review.")
        ask = Asked(time.time(), service, id, game)
        if conn.execute("""SELECT 1 FROM address_allowances
                WHERE address = ? AND service = ? AND id = ? AND admitted >= ?""",
                (address, service.value, id, ask.t - DAY_SECONDS)).fetchone() is not None:
            return None
        if not self._has_capacity(conn, address, ask, limit):
            self.refused += 1
            raise PlayerError("review_limit", f"{address} has used its day's {what}.")
        return self._add(conn, address, ask)

    def admit(self, address: str, id: str, game: str, service: Service) -> Asked | None:
        with self.database.write_transaction() as conn:
            return self.admit_in(conn, address, id, game, service)

    @staticmethod
    def _traffic(conn: sqlite3.Connection, address: str) -> tuple[bool, bool]:
        now = time.time()
        count, games, recent = conn.execute("""SELECT COUNT(*), COUNT(DISTINCT game), COUNT(*) FILTER(WHERE admitted >= ?)
            FROM address_allowances WHERE address = ? AND service = ? AND admitted >= ?""",
            (now - BURST_WINDOW_SECONDS, address, Service.REVIEW.value, now - DAY_SECONDS)).fetchone()
        return count > BATCH_REVIEWS or games > BATCH_GAMES, recent > BURST_REVIEWS

    def review_priority_in(self, conn: sqlite3.Connection, address: str, client: str = BROWSER) -> MessagePriority:
        batched, bursting = self._traffic(conn, address)
        return MessagePriority.NORMAL if client == SCRIPT or batched or bursting else MessagePriority.HIGH

    def batched(self, address: str) -> bool:
        with self.database.connection() as conn:
            return self._traffic(conn, address)[0]

    def bursting(self, address: str) -> bool:
        with self.database.connection() as conn:
            return self._traffic(conn, address)[1]

    def review_ids_in(self, conn: sqlite3.Connection, address: str, *, exclude: str | None = None) -> frozenset[str]:
        rows = conn.execute("""SELECT id FROM address_allowances
                WHERE address = ? AND service = ? AND admitted >= ?""",
                (address, Service.REVIEW.value, time.time() - DAY_SECONDS))
        return frozenset(id for id, in rows if id != exclude)

    def review_ids(self, address: str, *, exclude: str | None = None) -> frozenset[str]:
        with self.database.connection() as conn:
            return self.review_ids_in(conn, address, exclude = exclude)

    def report(self, address: str, id: str, take: Callable[[sqlite3.Connection, float], None]) -> Asked:
        """Roll back the address charge if the report desk refuses this report."""
        with self.database.write_transaction() as conn:
            ask = Asked(time.time(), Service.REPORT, id, "")
            if not self._has_capacity(conn, address, ask, self.reports):
                raise PlayerError("report_limit", "Enough reports for now.")
            self._add(conn, address, ask)
            take(conn, ask.t)
            return ask


__all__ = [
    "Allowances", "Asked", "BATCH_GAMES", "BATCH_REVIEWS", "BURST_REVIEWS", "BURST_WINDOW_SECONDS",
    "EDITS", "LINKS", "MAX_QUEUED_PER_ADDRESS", "REPORTS", "REVIEWS", "Service",
]
