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
"""One request state machine for all games and storage owners."""

from abc import ABC, abstractmethod
from copy import deepcopy
import math
from numbers import Real
import time

from .layout import SeatLayout

from .decision import Decision, SeatConflict, StaleRequest, UnknownSeat
from .format import digest, encoded, is_hex_id


def remaining_time(timelimit, began):
    """Charge a game's public input validation to the same call budget."""
    if timelimit is not None and (isinstance(timelimit, bool) or not isinstance(timelimit, Real) or not math.isfinite(timelimit)):
        raise SeatConflict("A time limit must be finite seconds or None.")
    return None if timelimit is None else timelimit - (time.monotonic() - began)


class SeatCodec(ABC):
    @property
    @abstractmethod
    def layout(self) -> SeatLayout:
        """The physical history and typed snapshot/action regions."""

    @abstractmethod
    def start(self, settings):
        """Construct the authoritative game settings before accepting source events."""

    @abstractmethod
    def decode(self, snapshot: bytes):
        """Read the typed authoritative game state."""

    @abstractmethod
    def encode(self, state) -> bytes:
        """Encode every game register needed by the next call."""

    @abstractmethod
    def accept(self, state, events):
        """Apply source events and return their validated model input."""

    @abstractmethod
    def prepare(self, state):
        """Project the committed source state without accepting a delta again."""

    @abstractmethod
    def read(self, state, cache, prepared, *, ends_at):
        """Project source events and select an action using the optional cache."""

    @abstractmethod
    def encode_action(self, action):
        """Return the action's JSON data."""

    @abstractmethod
    def decode_action(self, value):
        """Restore an action from its committed receipt."""


class SeatService:
    def __init__(self, codec: SeatCodec, *, storage):
        self.codec, self.storage = codec, storage

    def start(self, seat_id: str, request_id: str, events, *, settings, timelimit: float | None) -> Decision:
        return self._execute(seat_id, request_id, events, settings = settings, starting = True, timelimit = timelimit)

    def drop_cache(self, seat_id: str) -> bool:
        return self.storage.drop_cache(seat_id)

    def close(self, seat_id: str) -> None:
        self.storage.remove(seat_id)

    def decide(self, seat_id: str, request_id: str, events, *, timelimit: float | None) -> Decision:
        return self._execute(seat_id, request_id, events, settings = None, starting = False, timelimit = timelimit)

    def _execute(self, seat_id, request_id, events, *, settings, starting, timelimit):
        began = time.monotonic()
        if timelimit is not None and (isinstance(timelimit, bool) or not isinstance(timelimit, Real) or not math.isfinite(timelimit)):
            raise SeatConflict("A time limit must be finite seconds or None.")
        ends_at = None if timelimit is None else began + timelimit
        if not is_hex_id(seat_id) or not is_hex_id(request_id):
            raise SeatConflict("Seat and request ids are exactly 32 lowercase hexadecimal characters.")
        try:
            request_digest = digest(encoded(dict(seat_id = seat_id, events = events,
                                                 starting = starting, settings = settings)))
        except (TypeError, ValueError) as error:
            raise SeatConflict("A request body must contain finite JSON data.") from error
        lease = self.storage.start(seat_id, layout = self.codec.layout) if starting else self.storage.acquire(seat_id)
        with lease as record:
            if record.bounds != self.codec.layout.bounds:
                raise SeatConflict("Stored authoritative bounds differ from the game format.")
            if not starting and record.answer is None:
                raise UnknownSeat(seat_id)
            latest = record.answer
            if latest is not None and latest["request_id"] == request_id:
                if latest["digest"] != request_digest:
                    raise SeatConflict("The same request id names different events or settings.")
                if not latest["timed_out"]:
                    return Decision(request_id, self.codec.decode_action(deepcopy(latest["action"])), False)
            elif request_id in record.recent_ids:
                raise StaleRequest("The request id predates the newest retained answer.")
            else:
                latest = None
            state = self.codec.start(settings) if starting and latest is None else self.codec.decode(record.snapshot)
            prepared = self.codec.accept(state, events) if latest is None else self.codec.prepare(state)
            snapshot = self.codec.encode(state)
            timed_out = ends_at is not None and time.monotonic() >= ends_at
            action = None
            if not timed_out:
                with record.cache(layout = self.codec.layout.cache) as cache:
                    action = self.codec.read(state, cache, prepared, ends_at = ends_at)
                timed_out = ends_at is not None and time.monotonic() >= ends_at
                if timed_out:
                    action = None
            answer = dict(request_id = request_id, digest = request_digest,
                          action = self.codec.encode_action(action), timed_out = timed_out)
            record.publish(snapshot, answer = answer)
            return Decision(request_id, action, timed_out)
