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
"""Shared source envelope for one seat's current hand."""

from dataclasses import asdict, dataclass
from typing import ClassVar

from riichi_runtime.seats.decision import CorruptSeat, SnapshotTooLarge
from riichi_runtime.seats.format import decoded, encoded
from riichi_runtime.rules.errors import MahjongInputError

from .mjai_events import EVENT_FIELDS, check_fields
from .seat_layout import MAX_SNAPSHOT_BYTES

MAX_HAND_EVENTS = 4096


def check_opening_seat(opening, seat):
    check_fields(opening, EVENT_FIELDS, "game opening")
    if opening["type"] != "start_game" or ("id" in opening and (type(opening["id"]) is not int or opening["id"] != seat)):
        raise MahjongInputError("A new game begins with start_game for the declared seat.")


@dataclass
class SeatEvents:
    schema: ClassVar[str]
    settings: dict
    opening: dict | None
    events: list[dict]

    def _encode(self) -> tuple[dict, bytes]:
        if type(self.events) is not list or len(self.events) > MAX_HAND_EVENTS:
            raise SnapshotTooLarge("The current hand exceeds its typed event bound.")
        settings = self._validate_source()
        raw = encoded(dict(schema = self.schema, settings = settings,
                           opening = self.opening, events = self.events))
        if len(raw) > MAX_SNAPSHOT_BYTES:
            raise SnapshotTooLarge("Seat snapshot exceeds its 2 MiB bound.")
        return settings, raw

    def encode(self) -> bytes:
        return self._encode()[1]

    @classmethod
    def decode(cls, raw: bytes):
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_SNAPSHOT_BYTES:
            raise CorruptSeat("Invalid event-snapshot region.")
        data = decoded(raw)
        if type(data) is not dict or set(data) != {"schema", "settings", "opening", "events"} or data["schema"] != cls.schema:
            raise CorruptSeat("Invalid event-snapshot schema.")
        state = cls(data["settings"], data["opening"], data["events"])
        try:
            state.settings, _ = state._encode()
        except (ValueError, TypeError, KeyError) as error:
            raise CorruptSeat("Invalid committed game settings or source events.") from error
        return state

    def prefix_key(self, identity, count):
        from riichi_runtime.seats.format import digest
        return digest(encoded(dict(identity = asdict(identity), settings = self.settings,
                                   opening = self.opening, events = self.events[:count])))
