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
"""Shared physical-wall layout, event matching and native recorded-play replay.

The caller supplies the filler for unobserved wall places and the native table.
No filler tile may be consumed when replaying a record.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable, Sequence

import numpy as np
from riichienv import Phase

from riichi_runtime.rules.errors import MahjongInputError
from .mjai_tiles import DORA_INDEX, TILE_NAMES, tile_id
from .riichienv_adapter import tile_kind, wall_indices
from .table_rules import TABLES, TableRules

REPLACING = {"ankan", "kakan", "daiminkan", "kita"}
PLAY = {"tsumo", "dahai", "reach", "chi", "pon"} | REPLACING
LIVE_FLOOR = 14


class RecordError(MahjongInputError):
    """A record that cannot be played on its physical wall."""


class BranchError(RecordError):
    """A record that cannot be branched at the supplied point."""


class IncompleteRecord(RecordError):
    """A native draw or discard has no corresponding recorded play."""


@dataclass(frozen = True)
class WallLayout:
    """What the record shows of one hand's wall: each place's tile, and each live draw as (event index, seat, place)."""

    rules: TableRules
    placed: dict[int, int]
    draws: list[tuple[int, int, int]]


def wall_layout(dealt: list[list[str]], events: list[dict], doras: list[str], uras: list[str]) -> WallLayout:
    """Place recorded deals, draws and indicators on one physical wall."""

    rules = TABLES[len(dealt)]
    # The undealt portion is dealer-independent. Front draws remove a slot,
    # raising the first reachable live slot by one for each replacement.
    sources = wall_indices(rules, dealer = 0)
    placed = {DORA_INDEX - 2 * index: tile_id(name) for index, name in enumerate(doras) if name != "?"}
    placed.update({DORA_INDEX - 1 - 2 * index: tile_id(name) for index, name in enumerate(uras) if name != "?"})
    for seat, hand in enumerate(dealt):
        if len(hand) != 13 or "?" in hand:
            raise RecordError(f"Seat {seat} is not dealt thirteen known tiles.")
        for index, name in enumerate(hand):
            placed[rules.first_hand + 13 * seat + index] = tile_id(name)
    live, replacements, replacing = rules.first_hand - 1, 0, False
    draws = []
    for index, event in enumerate(events):
        if event["type"] in REPLACING:
            replacing = True
        elif event["type"] == "tsumo":
            if replacing:
                if replacements >= rules.replacements:
                    raise RecordError("Play draws beyond the available replacement tiles.")
                place, replacements, replacing = sources[replacements], replacements + 1, False
            else:
                if live < LIVE_FLOOR + replacements:
                    raise RecordError("Play draws beyond the end of the live wall.")
                place, live = sources[live], live - 1
                if event["pai"] != "?":
                    draws.append((index, event["actor"], place))
            if event["pai"] != "?":
                placed[place] = tile_id(event["pai"])
    return WallLayout(rules, placed, draws)


def unobserved_tiles(rules: TableRules, placed: dict[int, int]) -> np.ndarray:
    """The tiles a wall holds besides the ``placed`` ones, sorted."""

    rest = rules.inventory()
    rest.subtract(placed.values())
    for tile, count in rest.items():
        if count < 0:
            raise RecordError(f"Too many copies of {TILE_NAMES[tile]} for a {rules.players}-player red-five wall.")
    return np.asarray(sorted(rest.elements()), dtype = np.int8)


def placed_wall(placed: dict[int, int], fill: Sequence[int]) -> np.ndarray:
    """The ``placed`` tiles where they are placed, and ``fill``, an order of the unobserved tiles, in the other places
    in place order."""

    wall = np.empty(len(placed) + len(fill), dtype = np.int8)
    free = np.ones(len(wall), dtype = bool)
    for index, tile in placed.items():
        wall[index], free[index] = tile, False
    wall[free] = fill
    return wall


def complete_wall(rules: TableRules, placed: dict[int, int], fill: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """Complete unobserved slots with the caller's explicit filler."""

    return placed_wall(placed, fill(unobserved_tiles(rules, placed)))


def spread_tiles(tiles: np.ndarray) -> np.ndarray:
    """Fixed spread for slots a normalization replay must never observe."""

    copies, spread = Counter(), []
    for tile in tiles:
        spread.append((copies[int(tile)], int(tile)))
        copies[int(tile)] += 1
    return np.asarray([tile for _, tile in sorted(spread)], dtype = np.int8)


def same_event(actual: dict, expected: dict) -> bool:
    """Whether the rules wrote the record's event: a meld's tiles and a deal's hands in any order, as logs keep them."""

    actual, expected = dict(actual), dict(expected)
    for event in (actual, expected):
        if "consumed" in event:
            event["consumed"] = sorted(event["consumed"])
        if "tehais" in event:
            event["tehais"] = [sorted(hand, key = tile_id) for hand in event["tehais"]]
    return actual == expected


class RecordedReplay:
    """Match PLAY events to the source while retaining each native event batch.

    Dora/reach_accepted order is not compared: immediate-open rooms announce
    their indicators earlier than the table's Tenhou wire order. The source supplies the
    original order and the live table supplies the continuing state.
    """

    def __init__(self, table, expected: list[dict], opening: list[dict]):
        self.table = table
        self.expected = [event for event in expected if event["type"] in PLAY]
        self._indices = [index for index, event in enumerate(expected) if event["type"] in PLAY]
        self.position = 0
        self.opening = opening

    def consume(self, events: list[dict]) -> None:
        for event in events:
            if event["type"] not in PLAY:
                continue
            if self.position == len(self.expected):
                raise IncompleteRecord("The play stops where the rules need more play (a draw or discard is missing).")
            expected = self.expected[self.position]
            if not same_event(event, expected):
                index = self._event_offset + self._indices[self.position]
                reason = "missing_information" if expected.get("pai") == "?" else "outside_our_rules"
                raise RecordError(f"Recorded event {index}: {expected!r}; the rules write {event!r}.", reason = reason)
            self.position += 1

    def actions(self, expected: dict) -> dict[int, int]:
        index = self._event_offset + self._indices[self.position]
        deciding = self.table.deciding()
        if expected["type"] in self.table.rules.calls and expected["actor"] not in deciding:
            raise BranchError(f"Recorded event {index}: {expected!r} is outside our playing rules.",
                              reason = "outside_our_rules")
        actions = {}
        for seat in deciding:
            choices = self.table.options(seat)
            option = next((option for option in choices if same_event(option, expected)), None)
            if option is None and (self.table.env.phase == Phase.WaitAct or
                                   expected["type"] in self.table.rules.calls and expected["actor"] == seat):
                reason = "outside_our_rules"
                if expected["type"] == "dahai":
                    hand = self.table.env.hands[self.table.rotation.native_seat(seat)]
                    if expected["pai"] == "?":
                        reason = "missing_information"
                    elif tile_id(expected["pai"]) not in {tile_kind(identity) for identity in hand}:
                        reason = "hand_not_rebuilt"
                raise BranchError(f"Recorded event {index}: {expected!r} is outside our playing rules for seat {seat}.",
                                  reason = reason)
            actions[seat] = self.table.action_of(seat, option if option is not None else dict(type = "none"))
        return actions

    def to_point(self, hand: list[dict], point: int, step: Callable, *, event_offset: int) -> int:
        """Reach the source point by whole native steps, including the opening draw.

        The rules may draw in the same step as a discard, kan or North extraction.
        Map the last consumed play back to its source index, retaining intervening
        announcements in their recorded order.
        """

        self._event_offset = event_offset
        self.consume(self.opening)
        while self._indices[self.position - 1] + 1 < point:
            if self.position == len(self.expected):
                raise BranchError("The point has no rebuilt recorded position.", reason = "hand_not_rebuilt")
            previous = self.position
            events, _ = step(self.actions(self.expected[previous]))
            self.consume(events)
            if self.table.over:
                index = event_offset + self._indices[previous]
                raise BranchError(f"Recorded event {index}: {self.expected[previous]!r} ends the hand "
                                  "under our playing rules before the branch point.", reason = "outside_our_rules")
            if self.position == previous:
                raise RuntimeError("A recorded replay step made no progress through the source's play.")
        resolved = self._indices[self.position - 1] + 1
        self.events = list(hand[:resolved])
        for index, event in enumerate(self.events, start = event_offset):
            if event.get("dora_marker") == "?":
                raise BranchError(f"Recorded event {index} has no known indicator.", reason = "missing_information")
        return resolved
