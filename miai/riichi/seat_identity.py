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
"""Room seat identities shared by replay, admission and garbage collection."""

from collections import Counter
import sqlite3

from miai.server.room_store import RoomStore
from miai.server.seats.identity import seat_request_id

ROOM_GAME = 0


def room_identity(code: str, created: float) -> str:
    return seat_request_id("table", dict(code = code, created = created))


def seat_identity(room: str, game: int, seat: int, incarnation: int) -> str:
    return seat_request_id('room-seat', dict(room = room, game = game, seat = seat, incarnation = incarnation))


def room_seat_ids_in(conn: sqlite3.Connection) -> set[str]:
    """Derive the same seat identities as replay without loading walls or running the game."""
    rooms = RoomStore.creations_in(conn, game = "riichi", states = ("active", "closed"))
    if not rooms:
        return set()
    restarts = Counter((code, event["seat"]) for code, event in
                       RoomStore.events_of_kind_in(conn, game = "riichi", kind = "seat_restart"))
    reserved = set()
    for code, (_, meta, created) in rooms.items():
        room = room_identity(code, created)
        for position, info in meta["seats"].items():
            if info["kind"] == "bot":
                seat = int(position)
                reserved.add(seat_identity(room, ROOM_GAME, seat, restarts[code, seat]))
    return reserved
