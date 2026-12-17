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
"""Actor-free periodic collection of abandoned seats through Riichi runtime's public storage API."""

from __future__ import annotations

from collections.abc import Callable
import sqlite3

from miai.server.database import Database
from miai.server.seats.admission import CACHE_IDLE_SECONDS, IDLE_SECONDS
from miai.server.seats.turns import Decisions

RoomSeats = Callable[[sqlite3.Connection], set[str]]


def collect_idle(storage, *, protected: set[str]) -> tuple[int, int, int]:
    closed, dropped = 0, 0
    for seat in storage.list():
        if seat.seat_id not in protected and storage.close_if_idle(seat.seat_id, IDLE_SECONDS):
            closed += 1
        elif storage.drop_cache_if_idle(seat.seat_id, CACHE_IDLE_SECONDS):
            dropped += 1
    removed = storage.remove_stale_staging(IDLE_SECONDS)
    return closed, dropped, removed


def collect_seats(storages: dict, database: Database, room_seats: RoomSeats) -> dict[str, tuple[int, int, int]]:
    """Protect table seats across turns, worker restarts and outstanding broker deliveries."""
    with database.read_transaction() as conn:
        owned = room_seats(conn) | Decisions.unsettled_seats_in(conn)
    return {origin: collect_idle(storage, protected = owned if origin == "internal" else set())
            for origin, storage in storages.items()}
