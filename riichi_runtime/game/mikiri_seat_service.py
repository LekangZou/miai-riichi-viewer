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
"""Event-authoritative three- and four-player Riichi seats using Mikiri's native ring."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import time

import numpy as np
from mikiri import MikiriMjaiSession

from riichi_runtime.seats.decision import Decision, SeatConflict
from riichi_runtime.seats.service import SeatService, remaining_time
from riichi_runtime.seats.storage import CachedPrefix
from riichi_runtime.rules.errors import MahjongInputError

from .mikiri_descriptor import MikiriSnapshotIdentity
from .mikiri_model import MikiriModel
from .mjai_events import check_stream, check_table_events, check_view
from .mjai_tiles import rules_action, table_reaction
from .review import Option
from .seat_common import MahjongAction, MahjongOptions, MahjongSeatCodec, MahjongSeatService
from .seat_events import SeatEvents, check_opening_seat
from .table_rules import TABLES, TableRules


def table_settings(value, rules):
    if type(value) is not dict or set(value) != {"seat", "bot", "east"}:
        raise MahjongInputError("Every game setting is required.")
    if type(value["seat"]) is not int or value["seat"] not in rules.seats or type(value["east"]) is not bool:
        raise MahjongInputError("A game requires an explicit seat index and east flag.")
    if type(value["bot"]) is not str:
        raise MahjongInputError("A game requires a bot ID.")
    return dict(value)


class MikiriEventSnapshot(SeatEvents):
    schema = "mikiri_events_v2"

    @property
    def rules(self) -> TableRules:
        players = self.opening.get("num_players")
        if type(players) is not int or players not in TABLES or self.opening.get("aka_flag") is not True:
            raise MahjongInputError("start_game must declare three or four players with red fives.")
        return TABLES[players]

    def _validate_source(self) -> dict:
        check_opening_seat(self.opening, self.settings["seat"])
        rules = self.rules
        settings = table_settings(self.settings, rules)
        check_table_events(self.events, rules)
        check_view([self.opening, *self.events], settings["seat"])
        return settings


@dataclass
class Projection:
    session: MikiriMjaiSession
    frames: list[tuple[np.ndarray, np.ndarray]]
    counts: list[int]  # event prefix length -> number of emitted rows in this hand


def _option(event: dict, probability: float) -> Option:
    return Option(rules_action(event), table_reaction(event), probability, (), None)


def _probabilities(logits: np.ndarray) -> np.ndarray:
    weights = np.exp(logits.astype(np.float64) - float(logits.max()))
    return weights / weights.sum()


@dataclass(frozen = True)
class Selection:
    action: MahjongAction
    choices: MahjongOptions

    @classmethod
    def idle(cls):
        return cls(MahjongAction(dict(type = "none"), None, None), MahjongOptions((), ()))

    @classmethod
    def from_policy(cls, state, prepared, logits):
        mask = prepared.frames[-1][1]
        legal = mask.astype(bool)
        if not legal.any():
            return cls.idle()
        probabilities = np.zeros_like(logits)
        probabilities[legal] = _probabilities(logits[legal])
        result = prepared.session.format_external_result(
            logits, probabilities, mask, frames_consumed = 0, is_live_write = False)
        if not result["acted"]:
            return cls.idle()

        # The actor chooses one atomic action. Only the displayed declaration
        # probability sums over tiles. Its discard distribution is conditional.
        ordinary, declarations = [], []
        for row in result["top_k"]:
            event = row["mjai"]
            if event["type"] == "reach_dahai":
                declarations.append(row)
            else:
                ordinary.append(_option(event, float(probabilities[row["action_id"]])))
        seat = state.settings["seat"]
        echo = state.events[-1]["type"] == "reach" and state.events[-1]["actor"] == seat
        reply = table_reaction(result["reply"])
        discards = ()
        if declarations:
            ids = [row["action_id"] for row in declarations]
            ordinary.append(_option(dict(type = "reach", actor = seat), float(probabilities[ids].sum())))
            ordinary.sort(key = lambda option: -option.probability)
            if echo or reply["type"] == "reach":
                conditional = _probabilities(logits[ids])
                discards = tuple(_option(dict(declarations[i]["mjai"], type = "dahai"), float(conditional[i]))
                                 for i in np.argsort(-conditional, kind = "stable"))
        if echo:
            if not discards:
                raise MahjongInputError("No legal riichi discard after reach.")
            best = discards[0]
            return cls(MahjongAction(best.event, best.action, None), MahjongOptions(discards, ()))
        action = MahjongAction(reply, rules_action(reply), discards[0].action if discards else None)
        return cls(action, MahjongOptions(tuple(ordinary), discards))


@dataclass(frozen = True)
class PrefixIdentity:
    snapshot: MikiriSnapshotIdentity
    catalog_sha256: str


class MikiriCodec(MahjongSeatCodec):
    name = "Mikiri Riichi"

    def __init__(self, model: MikiriModel, identity: MikiriSnapshotIdentity):
        self.model, self.identity = model, identity
        catalog = model.library.path.with_name("mikiri.json").read_bytes()
        self.prefix_identity = PrefixIdentity(identity, hashlib.sha256(catalog).hexdigest())

    @property
    def layout(self):
        return self.model.layout

    def start(self, settings):
        return MikiriEventSnapshot(settings, None, [])

    def decode(self, snapshot):
        state = MikiriEventSnapshot.decode(snapshot)
        if state.rules.players != self.model.players:
            raise SeatConflict("Stored game and Mikiri model have different player counts.")
        return state

    def accept(self, state, events):
        if events and events[0]["type"] == "start_game":
            if state.opening is not None:
                raise MahjongInputError("A new game uses start(), with its per-game settings.")
            state.opening = deepcopy(events[0])
            events = events[1:]
            if state.rules.players != self.model.players:
                raise MahjongInputError("Game and Mikiri model have different player counts.")
            state.settings = table_settings(state.settings, state.rules)
            check_opening_seat(state.opening, state.settings["seat"])
        check_table_events(events, state.rules)
        check_view([state.opening, *events], state.settings["seat"])
        state.events.extend(deepcopy(events))
        return self.prepare(state)

    def prepare(self, state) -> Projection:
        settings = state.settings
        session = self.model.handle.new_mjai_session(
            seat = settings["seat"], east_only = settings["east"], bot = settings["bot"], top_k = self.model.info.actions)
        frames, counts = [], [0]
        start = 0
        try:
            session.apply_event_only(state.opening)
            for index, event in enumerate(state.events):
                emitted, reset, cells, mask = session.apply_and_project(event)
                if reset:
                    start = index
                    frames.clear()
                    counts = [0]
                if emitted:
                    frames.append((cells, mask))
                counts.append(len(frames))
        except RuntimeError as error:
            session.close()
            raise MahjongInputError(str(error)) from error
        # Accept the entire transition before retiring the preceding hand.
        state.events = state.events[start:]
        return Projection(session, frames, counts)

    def committed(self, state):
        return self.prepare(state)

    def _rows(self, state, stored, prepared, ends_at):
        frames, counts = prepared.frames, prepared.counts
        prefix = stored.prefix
        hit = (prefix is not None and prefix.event_count <= len(state.events)
               and prefix.position == counts[prefix.event_count]
               and prefix.key == state.prefix_key(self.prefix_identity, prefix.event_count))
        if hit:
            logits = np.frombuffer(prefix.logits, dtype = "<f4")
            hit = logits.shape == (self.model.info.actions,) and bool(np.isfinite(logits).all())
        if not hit:
            stored.clear()
        elif prefix.position == len(frames):
            return logits  # No ring attachment or writes for an unchanged boundary.

        history = stored.history
        ring = self.model.handle.wrap_ring(history.array, position = history.position,
                                           model_sha256 = bytes.fromhex(self.identity.model.artifact_sha256))
        try:
            capacity = history.layout.shape[3]
            for start in range(ring.position, len(frames), 8):
                if ends_at is not None and time.monotonic() >= ends_at:
                    if stored.invalidated and history.position:
                        self._publish(state, stored, counts.index(history.position), logits)
                    return None
                piece = frames[start:start + 8]
                cells, masks = map(np.stack, zip(*piece))
                if capacity:
                    for index in range(start, start + len(piece)):
                        history.claim(index % capacity)
                elif not stored.invalidated:
                    stored.invalidate()
                result = self.model.handle.advance(ring, cells, masks)
                history.position = ring.position
                logits = result.logits[-1]
                if not np.isfinite(logits).all():
                    raise FloatingPointError("Mikiri produced non-finite boundary logits.")
            self._publish(state, stored, len(state.events), logits)
            return logits
        finally:
            ring.close()

    def _publish(self, state, stored, count, logits):
        stored.publish(CachedPrefix(state.prefix_key(self.prefix_identity, count), count,
                                    stored.history.position, np.asarray(logits, dtype = "<f4").tobytes()))

    def _select(self, state, stored, prepared, ends_at):
        try:
            if not prepared.frames or state.events[-1]["type"] in ("end_kyoku", "end_game"):
                return Selection.idle()
            logits = self._rows(state, stored, prepared, ends_at)
            if logits is None:
                return None
            return Selection.from_policy(state, prepared, logits)
        finally:
            prepared.session.close()

    def read(self, state, cache, prepared, *, ends_at):
        selected = self._select(state, cache, prepared, ends_at)
        return None if selected is None else selected.action

    def options(self, state, stored, prepared):
        return self._select(state, stored, prepared, None).choices


class MikiriSeatService(MahjongSeatService):
    def start(self, seat_id: str, request_id: str, events: list[dict], *, seat: int,
              bot: str, east: bool,
              timelimit: float | None) -> Decision[MahjongAction]:
        began = time.monotonic()
        check_stream(events)
        if not events or events[0]["type"] != "start_game":
            raise MahjongInputError("A new game begins with start_game.")
        settings = dict(seat = seat, bot = bot, east = east)
        return self.service.start(seat_id, request_id, events, settings = settings, timelimit = remaining_time(timelimit, began))


class MikiriSeats(MikiriSeatService):
    def __init__(self, model: MikiriModel, *, storage, identity: MikiriSnapshotIdentity):
        if identity != model.identity.at_pin(identity.pin_sha):
            raise ValueError("Mikiri model identity differs from the seat identity.")
        self.model, self.identity, self.storage = model, identity, storage
        self.codec = MikiriCodec(model, identity)
        self.service = SeatService(self.codec, storage = storage)
