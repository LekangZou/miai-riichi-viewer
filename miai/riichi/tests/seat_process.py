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
from dataclasses import dataclass
from copy import deepcopy
import struct
from types import SimpleNamespace
from riichi_runtime.seats.format import decoded, encoded, digest
from riichi_runtime.seats.service import SeatCodec, SeatService
from riichi_runtime.seats.storage import CachedPrefix
from riichi_runtime.seats.layout import ByteLayout, SeatLayout

@dataclass
class State:
    seat: int
    events: list[int]


class CountingCodec(SeatCodec):
    layout = SeatLayout(ByteLayout((1, 2, 1, 2, 2), "bfloat16"), 4096, 512, 8)

    def __init__(self):
        self.calls, self.frames = 0, 0

    def start(self, settings):
        return State(settings["seat"], [])

    def decode(self, snapshot):
        value = decoded(snapshot)
        return State(value["seat"], value["events"])

    def encode(self, state):
        return encoded(dict(seat = state.seat, events = state.events))

    def accept(self, state, events):
        if any(type(event) is not int for event in events):
            raise ValueError("A constructed event is an integer.")
        state.events.extend(events)
        return self.prepare(state)

    def prepare(self, state):
        return tuple(state.events)

    def key(self, state, count):
        return digest(encoded(dict(seat = state.seat, events = state.events[:count])))

    def read(self, state, cache, prepared, *, ends_at):
        self.calls += 1
        if not state.events:
            return 0
        prefix = cache.prefix
        hit = (prefix is not None and prefix.position == prefix.event_count <= len(state.events)
               and prefix.key == self.key(state, prefix.event_count))
        if hit:
            total, = struct.unpack("<q", prefix.logits)
        else:
            cache.clear()
            total = 0
        history = cache.history
        for event in state.events[history.position:]:
            total += event
            slot = history.claim(history.position % history.layout.shape[3])
            history.array[:, :, :, slot].fill(total)
            history.position += 1
            self.frames += 1
        cache.publish(CachedPrefix(self.key(state, len(state.events)), len(state.events), history.position, struct.pack("<q", total)))
        return total

    def encode_action(self, action):
        return action

    def decode_action(self, value):
        return value

@dataclass
class EventState:
    settings: dict
    events: list[dict]


class EventCodec(CountingCodec):
    def start(self, settings):
        return EventState(settings, [])

    def encode(self, state):
        return encoded(dict(settings = state.settings, events = state.events))

    def decode(self, raw):
        return EventState(**decoded(raw))

    def accept(self, state, events):
        state.events.extend(deepcopy(events))
        return self.prepare(state)

    def read(self, state, cache, prepared, *, ends_at = None):
        import numpy as np
        from riichi_runtime.game.host.table import MahjongHostTable
        from riichi_runtime.game.mjai_tracker import Tracker
        from riichi_runtime.game.mjai_tiles import reaction
        table = MahjongHostTable(version = 'host', reward = {"A": (9, 3, 3, 1), "B": (6, 6, 6, 1), "C": (3, 3, 9, 1)}[state.settings['bot']], east = state.settings['east'])
        tracker = Tracker(table, state.settings['seat'])
        for event in state.events:
            tracker.feed(event)
        if tracker.problem:
            raise RuntimeError(tracker.problem)
        decision = tracker.decision()
        native = None if decision is None else int(np.flatnonzero(decision.mask)[0])
        event = dict(type = 'none') if decision is None else reaction(native, decision.view)
        event['accepted_events'] = len(state.events)
        return dict(event = event, native_action = native, riichi_discard = None)


class Seats:
    def __init__(self, storage, directory):
        self.service, self.directory = SeatService(EventCodec(), storage = storage), directory

    def start(self, seat_id, request_id, events, *, timelimit, **settings):
        return self.service.start(seat_id, request_id, events, settings = settings, timelimit = timelimit)

    def decide(self, seat_id, request_id, events, *, timelimit):
        blocked = self.directory / 'blocked-seat'
        if blocked.exists() and seat_id == blocked.read_text().strip() and not (self.directory / 'released-seat').exists():
            (self.directory / 'pending-seat').touch()
            with (self.directory / 'release-seat').open('rb', buffering = 0) as release:
                assert release.read(1) == b'x'
            (self.directory / 'released-seat').touch()
        return self.service.decide(seat_id, request_id, events, timelimit = timelimit)

    def options(self, seat_id, request_id):
        return SimpleNamespace(options = (), riichi_discards = ())

    def close(self, seat_id):
        self.service.close(seat_id)
