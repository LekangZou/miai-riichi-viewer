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
"""One tile, wall and action boundary for the unchanged RiichiEnv wheel.

Our action ids describe tile kinds (including three red fives). RiichiEnv's
actions name physical copies. Equivalent copies share one choice here, while
discarding the drawn copy remains distinct from discarding a held copy.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from typing import Callable, Sequence

from riichienv import Action as NativeAction, ActionType, GameType, RiichiEnv

from riichi_runtime.mahjax.red_mahjong.action import Action
from .mjai_tiles import DORA_INDEX, TILE_NAMES, call_action, kan_action, tile_id
from .table_rules import SANMA, YONMA, TableRules

_MODES = {
    YONMA: {"single": GameType.YON_IKKYOKU, "east": GameType.YON_TONPUSEN, "south": GameType.YON_HANCHAN},
    SANMA: {"single": GameType.SAN_IKKYOKU, "east": GameType.SAN_TONPUSEN, "south": GameType.SAN_HANCHAN},
}
_BY_MODE = {mode: rules for rules, modes in _MODES.items() for mode in modes.values()}
_BY_SIZE = {rules.wall_size: rules for rules in _MODES}


def wall_rules(wall: Sequence[int]) -> TableRules:
    if len(wall) not in _BY_SIZE:
        raise ValueError("A wall needs a complete 136-tile inventory or a complete 108-tile inventory.")
    return _BY_SIZE[len(wall)]


def game_mode(rules: TableRules, length: str) -> GameType:
    if length not in _MODES[rules]:
        raise ValueError(f"Unknown game length {length!r}.")
    return _MODES[rules][length]


def table_rules(env: RiichiEnv) -> TableRules:
    return _BY_MODE[env.game_mode]


_RED_IDENTITIES = {16: 34, 52: 35, 88: 36}
_DIRECT_ACTIONS = {
    ActionType.RIICHI: Action.RIICHI,
    ActionType.TSUMO: Action.TSUMO,
    ActionType.RON: Action.RON,
    ActionType.PASS: Action.PASS,
    ActionType.KYUSHU_KYUHAI: Action.KYUUSHU,
}
_CALLS = {ActionType.CHI: "chi", ActionType.PON: "pon", ActionType.DAIMINKAN: "daiminkan"}


@dataclass(frozen = True)
class SeatRotation:
    """The fresh game's first dealer is native seat zero, with East 1 unchanged."""

    first_dealer: int
    rules: TableRules

    def __post_init__(self) -> None:
        if self.first_dealer not in self.rules.seats:
            raise ValueError(f"Not a first dealer: {self.first_dealer!r}.")
        assert all(self.public_seat(self.native_seat(seat)) == seat and
                   self.native_seat(self.public_seat(seat)) == seat for seat in self.rules.seats)

    def native_seat(self, seat: int) -> int:
        return (seat - self.first_dealer) % self.rules.players

    def public_seat(self, seat: int) -> int:
        return (seat + self.first_dealer) % self.rules.players

    def native_values(self, values: Sequence) -> list:
        if len(values) != self.rules.players:
            raise ValueError("A seat array must have one entry per player.")
        return [values[self.public_seat(seat)] for seat in self.rules.seats]

    def public_values(self, values: Sequence) -> list:
        if len(values) != self.rules.players:
            raise ValueError("A seat array must have one entry per player.")
        return [values[self.native_seat(seat)] for seat in self.rules.seats]

    def native_event(self, event: dict) -> dict:
        return self._event(event, self.native_seat, self.native_values)

    def public_event(self, event: dict) -> dict:
        return self._event(event, self.public_seat, self.public_values)

    @staticmethod
    def _event(event: dict, seat: Callable[[int], int], values: Callable[[Sequence], list]) -> dict:
        event = dict(event)
        for field in ("actor", "target", "oya", "id", "pao"):
            if field in event and event[field] is not None:
                event[field] = seat(event[field])
        for field in ("scores", "deltas", "tehais", "names"):
            if field in event:
                event[field] = values(event[field])
        return event


def tile_kind(identity: int) -> int:
    """One of the wheel's 136 physical identities as our 37 tile kinds."""

    if not 0 <= identity < 136:
        raise ValueError(f"Not a physical Riichi tile: {identity!r}.")
    return _RED_IDENTITIES.get(identity, identity // 4)


def indicator_slots(rules: TableRules) -> range:
    """Internal slots cached as dora and ura by reset, before any front removals."""

    return range(rules.replacements, rules.replacements + DORA_INDEX + 1)


def wall_indices(rules: TableRules, *, dealer: int) -> list[int]:
    """Our source index at each position of RiichiEnv's internal wall.

    Live draws pop from the end; replacement draws remove index zero. After
    either draw, remove the same index from this list to retain provenance.
    ``reset(wall=...)`` consumes the reverse of this internal order.
    """

    if dealer not in rules.seats:
        raise ValueError(f"Not a dealer seat: {dealer!r}.")
    indices = list(range(rules.wall_size))
    # RiichiEnv pre-extracts indicators after its replacement area. Mahjax
    # puts them at 9..0, followed by the replacements at 10 and up.
    markers = indicator_slots(rules)
    indices[:markers.start] = range(DORA_INDEX + 1, markers.stop)
    indices[markers.start:markers.stop] = range(DORA_INDEX, -1, -1)
    dealt = [list(range(rules.first_hand + 13 * seat, rules.first_hand + 13 * (seat + 1))) for seat in rules.seats]
    at = rules.wall_size - 1
    for count in (4, 4, 4, 1):
        for offset in rules.seats:
            seat = (dealer + offset) % rules.players
            for _ in range(count):
                indices[at] = dealt[seat].pop(0)
                at -= 1
    return indices


def physical_wall(wall: Sequence[int], *, dealer: int) -> list[int]:
    """A full wall in our layout and 37-kind ids, as the wheel's reset input.

    Deals occupy the high end in seat order. Live draws descend from
    immediately below them, replacements ascend from 10, dora/ura from 9/8.
    """

    kinds = list(wall)
    rules = wall_rules(wall)
    if Counter(kinds) != rules.inventory():
        raise ValueError(f"A wall must contain the complete {rules.wall_size}-tile inventory.")
    copies: dict[int, list[int]] = defaultdict(list)
    for identity in rules.identities:
        copies[tile_kind(identity)].append(identity)
    internal = [copies[kinds[index]].pop() for index in wall_indices(rules, dealer = dealer)]
    return list(reversed(internal))


def action_event(env: RiichiEnv, seat: int, action: NativeAction) -> dict:
    """A native choice as the app's MJAI reaction, with public context filled in."""

    event = json.loads(action.to_mjai())
    kind = event["type"]
    if kind == "none":
        return dict(type = "none")
    event["actor"] = seat
    if kind == "dahai":
        event["tsumogiri"] = action.tile == env.drawn_tile
    elif kind == "hora":
        tsumo = action.action_type == ActionType.TSUMO
        event["target"] = seat if tsumo else env.last_discard[0]
        event["pai"] = TILE_NAMES[tile_kind(env.drawn_tile if tsumo else env.last_discard[1])]
    elif kind in ("chi", "pon", "daiminkan"):
        event["target"] = env.last_discard[0]
    elif kind == "ankan":
        del event["pai"]
        event["consumed"] = sorted(event["consumed"], key = tile_id)
    elif kind == "ryukyoku":
        return dict(type = "ryukyoku", actor = seat)
    return event


def action_id(action: NativeAction, *, drawn_tile: int | None) -> int:
    """A complete native legal action as a rules action id."""

    kind = action.action_type
    if kind in _DIRECT_ACTIONS:
        return _DIRECT_ACTIONS[kind]
    if kind == ActionType.KITA and action.tile is not None:
        return Action.NUM_ACTION  # North extraction follows the 87 common actions.
    if kind == ActionType.DISCARD:
        tile = tile_kind(action.tile)
        return Action.TSUMOGIRI if action.tile == drawn_tile else tile
    if kind in (ActionType.ANKAN, ActionType.KAKAN):
        return kan_action(tile_kind(action.tile))
    if kind in _CALLS:
        return call_action(_CALLS[kind], tile_kind(action.tile), [tile_kind(t) for t in action.consume_tiles])
    raise ValueError(f"Expected a four-player rules action or a North extraction with a tile: {action!r}.")


@dataclass(frozen = True)
class ActionChoice:
    action_id: int
    action: NativeAction
    event: dict


def action_choices(env: RiichiEnv, seat: int) -> list[ActionChoice]:
    """One native representative per legal rules id, in rules-id order."""

    choices: dict[int, ActionChoice] = {}
    for action in env._get_legal_actions(seat):
        index = action_id(action, drawn_tile = env.drawn_tile)
        event = action_event(env, seat, action)
        if index in choices:
            if choices[index].event != event:
                raise RuntimeError(f"Native actions for rules id {index} disagree: {choices[index].event}, {event}.")
        else:
            choices[index] = ActionChoice(index, action, event)
    return [choices[index] for index in sorted(choices)]


def native_action(env: RiichiEnv, seat: int, index: int) -> NativeAction:
    """The native action for a currently legal rules id, using the same map."""

    for choice in action_choices(env, seat):
        if choice.action_id == index:
            return choice.action
    raise ValueError(f"Seat {seat} cannot play rules action {index} now.")


def remaining_wall_slot(place: int, *, rules: TableRules, replacements: int) -> int:
    """An undealt source place as a remaining internal slot after front draws.

    The caller checks that a live source has not already been drawn.
    Only the initial deal permutation depends on the dealer.
    """

    if not 0 <= place < rules.first_hand or not 0 <= replacements <= rules.replacements:
        raise ValueError(f"Not an undrawn wall source: place {place}, replacements {replacements}.")
    internal = wall_indices(rules, dealer = 0).index(place)
    slot = internal - replacements
    if slot < 0:
        raise ValueError(f"Wall source {place} was already drawn as a replacement.")
    return slot
