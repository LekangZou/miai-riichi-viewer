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
"""Shared seat lifecycle and action receipts for Mahjong."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import time

from riichi_runtime.seats.decision import Decision, SeatConflict, StaleRequest, UnknownSeat
from riichi_runtime.seats.format import is_hex_id
from riichi_runtime.seats.service import SeatCodec, remaining_time

from .mjai_events import check_stream
from .review import Option


@dataclass(frozen = True)
class MahjongAction:
    event: dict
    native_action: int | None
    riichi_discard: int | None


@dataclass(frozen = True)
class MahjongOptions:
    """What a decision chose among: the legal reactions with the policy's probabilities, likeliest first, and, where
    the answer is a riichi, the discards it chose its declared tile among, from the step that answer read ahead.
    Each is empty where its decision is not open."""

    options: tuple[Option, ...]
    riichi_discards: tuple[Option, ...]


class MahjongSeatCodec(SeatCodec):
    def encode(self, state):
        return state.encode()

    def encode_action(self, action):
        return None if action is None else asdict(action)

    def decode_action(self, value):
        if value is None:
            return None
        if type(value) is not dict or set(value) != {"event", "native_action", "riichi_discard"}:
            raise ValueError("Invalid Mahjong action receipt.")
        return MahjongAction(**value)


class MahjongSeatService:
    """Shared request validation, receipt lookup and seat lifecycle for Mahjong codecs."""

    @property
    def layout(self):
        return self.codec.layout

    def decide(self, seat_id: str, request_id: str, events: list[dict], *, timelimit: float | None) -> Decision[MahjongAction]:
        began = time.monotonic()
        check_stream(events)
        return self.service.decide(seat_id, request_id, events, timelimit = remaining_time(timelimit, began))

    def options(self, seat_id: str, request_id: str) -> MahjongOptions:
        """What the seat's newest answer chose among, read from its committed events and never stored.

        ``request_id`` names that answer: once another is the newest this raises StaleRequest, and a timed-out answer,
        which chose nothing, SeatConflict. The cache is used and refilled as a decision's is; the committed state, its
        receipt and its last use stay as they were, so the same call returns the same options to float tolerance.
        """
        if not is_hex_id(seat_id) or not is_hex_id(request_id):
            raise SeatConflict("Seat and request ids are exactly 32 lowercase hexadecimal characters.")
        with self.storage.acquire(seat_id) as record:
            if record.bounds != self.codec.layout.bounds:
                raise SeatConflict("Stored authoritative bounds differ from the game format.")
            latest = record.answer
            if latest is None:
                raise UnknownSeat(seat_id)
            if latest["request_id"] != request_id:
                raise StaleRequest("The request id is not the seat's newest answer.")
            if latest["timed_out"]:
                raise SeatConflict("A timed-out answer chose among no options.")
            state = self.codec.decode(record.snapshot)
            with record.cache(layout = self.codec.layout.cache) as cache:
                return self.codec.options(state, cache, self.codec.committed(state))

    def drop_cache(self, seat_id: str) -> bool:
        return self.service.drop_cache(seat_id)

    def close(self, seat_id: str) -> None:
        self.service.close(seat_id)
