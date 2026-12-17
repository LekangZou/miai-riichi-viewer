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
"""A recorded game played on from a point inside one of its hands, under a named belief for what the record never shows.

``branch(events, at, belief)`` takes a game's complete MJAI events as ``read_tenhou6`` writes them and
the number of them that have happened. The hand that holds the point is dealt on a ``MahjongLiveTable`` from a
physical wall: every tile the record shows stands where the record places it (the deal, each live and replacement
draw, the dora and ura indicators), and ``belief`` places the tiles it never shows. RiichiEnv reaches the point by
executing its recorded moves from that wall. A move outside the playing rules refuses that request
with its source event index. The table is RiichiEnv's own stepped state.
A review frame inside a table step branches at that step's end, including any following draw performed by that
step. ``Branch.at`` is the resolved source event count; ``history`` keeps the game's actual events before it.

A belief is everything drawn at random for the hand, drawn once when the hand begins and kept: ``sample_belief``
draws it for the hand at a point, ``deal`` is what a caller keeps, and ``BELIEFS[name](**deal)`` is the same belief
again, so a branched hand played again from its deal and moves is the same hand. Both beliefs hold ``fill``, a
uniformly shuffled order of the tiles the record never shows; ``branch`` deals the physical wall with every tile the
record shows where the record places it and ``fill`` in the other places, so a kept belief can only ever complete the
record, never contradict it. ``RecordedWall``
("recorded-wall") draws in that wall's order, exactly a uniformly shuffled wall conditioned on what the record shows.
When a call changes the turn order, the same tile goes to a different seat.

``RecordedDraws`` ("recorded-draws") gives each seat the live draws the record shows it making after the point,
in their order, while it has any left that the live wall still reaches; a seat with none left draws a tile the
record never shows, uniformly among those still in reach, and only once those are gone one of another seat's
recorded draws, uniformly. Its ``order``, a uniformly random order of the wall's places drawn with ``fill``, makes
those choices: the candidate first in it. The candidates only ever narrow, so the first of them is a uniform choice
each time. A draw is placed by exchanging two undrawn live tiles before the step that draws it, so the rules see an
ordinary physical wall throughout. Replacement draws and indicators stay where the wall holds them. Each seat's own
draws are the record's for as long as the record has them. Where the record has a call after the point, which seat
drew which tile in it depended on the tiles themselves, so the seats' draws together are not exactly those of a
uniformly shuffled wall.

``BranchedTable.sources`` names where each draw and indicator after the point came from, in the order of the
``tsumo`` and ``dora`` events that show them: ``recorded``, the seat's own recorded draw or the tile the record shows
at that place; ``sampled``, a tile the record never shows; ``borrowed``, another seat's recorded draw.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Callable, Sequence

import numpy as np
from riichienv import RiichiEnv

from riichi_runtime.rules.errors import MahjongInputError
from .live_table import MahjongLiveTable
from .mjai_tiles import DORA_INDEX
from .riichienv_adapter import remaining_wall_slot, wall_indices, wall_rules
from .table_rules import TableRules
from .record_replay import (LIVE_FLOOR, BranchError, RecordedReplay, WallLayout,
                            placed_wall, unobserved_tiles, wall_layout)

WINDS = ("E", "S", "W", "N")


Shuffle = Callable[[np.ndarray], np.ndarray]  # a uniformly random permutation of what it is given


class RecordedWall:
    """Draw the next live tile in place, whoever is on turn."""

    name = "recorded-wall"

    def __init__(self, fill: Sequence[int]):
        self.fill = np.asarray(fill, dtype = np.int8)

    @classmethod
    def sampled(cls, rules: TableRules, placed: dict[int, int], shuffle: Shuffle) -> RecordedWall:
        """The tiles the record never shows, shuffled."""

        return cls(shuffle(unobserved_tiles(rules, placed)))

    @property
    def deal(self) -> dict:
        return dict(fill = self.fill.tolist())

    def reserve(self, placed: dict[int, int], draws: list[tuple[int, int]]) -> None:
        self._recorded = set(placed)

    def place_draw(self, seat: int, reach: Sequence[int]) -> tuple[int, str]:
        place = reach[-1]
        return place, "recorded" if place in self._recorded else "sampled"


class RecordedDraws:
    """The belief "recorded-draws": each seat draws what the record shows it drawing, then tiles the record never
    shows, uniformly, the first in ``order`` among those it could draw.

    A tile is known by the place it was dealt at (its token); exchanges on the table's wall move it."""

    name = "recorded-draws"

    def __init__(self, fill: Sequence[int], order: Sequence[int]):
        self.fill = np.asarray(fill, dtype = np.int8)
        self.order = np.asarray(order, dtype = np.int64)
        rules = wall_rules(self.order)
        self._rank = np.empty_like(self.order)
        self._rank[self.order] = np.arange(rules.wall_size)
        self._queues: dict[int, deque[int]] = {seat: deque() for seat in rules.seats}
        self._unseen: set[int] = set()
        self._unassigned: set[int] = set()
        self._token_at = np.arange(rules.wall_size)
        self._place_of = np.arange(rules.wall_size)

    @classmethod
    def sampled(cls, rules: TableRules, placed: dict[int, int], shuffle: Shuffle) -> RecordedDraws:
        """The tiles the record never shows, shuffled, and a shuffled order of the wall's places."""

        return cls(shuffle(unobserved_tiles(rules, placed)), shuffle(np.arange(rules.wall_size)))

    @property
    def deal(self) -> dict:
        return dict(fill = self.fill.tolist(), order = self.order.tolist())

    def reserve(self, placed: dict[int, int], draws: list[tuple[int, int]]) -> None:
        """The tiles the record never shows, and the live draws it shows after the point, as (seat, place): each
        seat's are kept for it, in order."""

        self._unseen = {place for place in range(len(self.order)) if place not in placed}
        # With fewer replacements, an indicator from the source may now
        # lie in the live wall. Its tile is known but no seat drew it.
        self._unassigned = set(placed).difference(place for _, place in draws)
        for seat, place in draws:
            self._queues[seat].append(place)

    def place_draw(self, seat: int, reach: Sequence[int]) -> tuple[int, str]:
        """The place whose tile ``seat`` draws next, among the live places still in ``reach``, and its source."""

        chosen, source = self.draw(seat, reach)
        if chosen != reach[-1]:
            self.exchange(reach[-1], chosen)
        return chosen, source

    def draw(self, seat: int, reach: Sequence[int]) -> tuple[int, str]:
        queue = self._queues[seat]
        while queue:
            token = queue.popleft()
            if int(self._place_of[token]) in reach:
                return int(self._place_of[token]), "recorded"
        unseen = [token for token in self._unseen if int(self._place_of[token]) in reach]
        if unseen:
            token = min(unseen, key = lambda token: self._rank[token])
            self._unseen.discard(token)
            return int(self._place_of[token]), "sampled"
        known = [token for token in self._unassigned if int(self._place_of[token]) in reach]
        if known:
            token = min(known, key = lambda token: self._rank[token])
            return int(self._place_of[token]), "recorded"
        owned = [(token, owner) for owner, tokens in self._queues.items() for token in tokens
                 if int(self._place_of[token]) in reach]
        if not owned:
            raise RuntimeError(f"Seat {seat} draws from a live wall with nothing left in reach.")
        token, owner = min(owned, key = lambda pair: self._rank[pair[0]])
        self._queues[owner].remove(token)
        return int(self._place_of[token]), "borrowed"

    def exchange(self, first: int, second: int) -> None:
        """Two places' tiles exchanged on the table's wall."""

        a, b = int(self._token_at[first]), int(self._token_at[second])
        self._token_at[first], self._token_at[second] = b, a
        self._place_of[a], self._place_of[b] = second, first


BELIEFS = {RecordedDraws.name: RecordedDraws, RecordedWall.name: RecordedWall}


class BranchedTable(MahjongLiveTable):
    """The native table of a branched hand: its live draws placed by the belief, each draw's source kept."""

    def __init__(self, env: RiichiEnv, belief: RecordedDraws | RecordedWall, recorded: set[int], *, first_dealer: int):
        super().__init__(env, length = "single", first_dealer = first_dealer)
        self.belief = belief
        self.sources: list[str] = []
        self._recorded = recorded  # places whose tile the record shows
        self._sources = wall_indices(self.rules, dealer = self.env.oya)
        self._doras = 0  # indicators turned after the first

    def replay(self, actions: dict[int, int]) -> tuple[list[dict], bool]:
        """A step of the record's own play: the wall's tiles as the record placed them."""

        events, over = super().play(actions)
        self._doras += sum(event["type"] == "dora" for event in events)
        return events, over

    def play(self, actions: dict[int, int]) -> tuple[list[dict], bool]:
        before = self.checkpoint()
        replacements = self.env.rinshan_draw_count
        stop = len(self.env.wall) + replacements
        events, over = super().play(actions)
        draws = [event for event in events if event["type"] == "tsumo"]
        if len(draws) > 1:
            raise RuntimeError("A single-hand continuation step drew more than one tile.")
        live = bool(draws) and self.env.rinshan_draw_count == replacements
        source = None
        if live:
            seat = draws[0]["actor"]
            reach = self._sources[LIVE_FLOOR + replacements:stop]
            chosen, source = self.belief.place_draw(seat, reach)
            if chosen != reach[-1]:
                self.restore(before)
                if (chosen in self._recorded) != (reach[-1] in self._recorded):
                    self._recorded.symmetric_difference_update((chosen, reach[-1]))
                self.exchange_wall_tiles(-1, remaining_wall_slot(chosen, rules = self.rules, replacements = replacements))
                events, over = super().play(actions)
        for event in events:
            if event["type"] == "tsumo" and live:
                self.sources.append(source)
            elif event["type"] == "tsumo":
                self.sources.append(self._dead(self._sources[replacements]))
            elif event["type"] == "dora":
                self.sources.append(self._dead(DORA_INDEX - 2 * (self._doras + 1)))
                self._doras += 1
        return events, over

    def _dead(self, place: int) -> str:
        return "recorded" if place in self._recorded else "sampled"

@dataclass(frozen = True)
class Branch:
    """A recorded game at a point of one of its hands: the events before it, and the table that plays on."""

    history: list[dict]
    table: BranchedTable

    @property
    def at(self) -> int:
        """The resolved point in the game's events, at the end of the frame's table step."""

        return len(self.history)


def _round(start: dict, rules: TableRules) -> int:
    return rules.players * WINDS.index(start["bakaze"]) + int(start["kyoku"]) - 1


def _hand(events: list[dict], at: int) -> tuple[int, list[dict], int, WallLayout]:
    """The hand holding review point ``at``: its first event's index, its events, the point inside it, and what the
    record shows of its wall."""

    if type(at) is not int or not 0 <= at <= len(events):
        raise BranchError("The point is not an event count inside the game.")
    if not events or events[0]["type"] != "start_game":
        raise BranchError("A game's events open with start_game.")
    first = max((index for index, event in enumerate(events[:at]) if event["type"] == "start_kyoku"), default = None)
    if first is None:
        raise BranchError("The point comes before the first hand.")
    end = next((index for index in range(first, len(events)) if events[index]["type"] == "end_kyoku"), None)
    if end is None:
        raise BranchError("The recorded hand has no end_kyoku.", reason = "hand_not_rebuilt")
    hand, point = events[first:end + 1], at - first
    if any(event["type"] in ("hora", "ryukyoku", "end_kyoku") for event in hand[:point]):
        raise BranchError("The point comes after the hand has ended.")
    start = hand[0]
    doras = [start["dora_marker"], *(event["dora_marker"] for event in hand if event["type"] == "dora")]
    uras = next((event["ura_markers"] for event in hand if event["type"] == "hora" and event.get("ura_markers")), [])
    return first, hand, point, wall_layout(start["tehais"], hand, doras, uras)


def sample_belief(events: list[dict], at: int, name: str, shuffle: Shuffle) -> RecordedDraws | RecordedWall:
    """Draw belief ``name`` for the hand holding review point ``at``, from ``shuffle``."""

    try:
        layout = _hand(events, at)[3]
        return BELIEFS[name].sampled(layout.rules, layout.placed, shuffle)
    except BranchError:
        raise
    except MahjongInputError as error:
        raise BranchError(str(error), reason = error.reason) from None


def branch(events: list[dict], at: int, belief: RecordedDraws | RecordedWall) -> Branch:
    """The game ``events`` at the end of the table step containing review point ``at``; ``Branch.at`` names it.
    ``belief`` was drawn for that hand (``sample_belief``) and is used up by the branch."""

    try:
        first, hand, point, layout = _hand(events, at)
        start = hand[0]
        native = MahjongLiveTable.from_wall(placed_wall(layout.placed, belief.fill), scores = start["scores"],
                                            length = "single", round_ = _round(start, layout.rules), honba = start["honba"],
                                            kyotaku = start["kyotaku"])
        table = BranchedTable(native.env, belief, set(layout.placed), first_dealer = native.rotation.first_dealer)
        replay = RecordedReplay(table, hand, table.opening(events[0]["names"])[1:])
        point = replay.to_point(hand, point, table.replay, event_offset = first)
        belief.reserve(layout.placed, [(seat, place) for index, seat, place in layout.draws if index >= point])
        return Branch(history = [*events[:first], *replay.events], table = table)
    except BranchError:
        raise
    except MahjongInputError as error:
        raise BranchError(str(error), reason = error.reason) from None
