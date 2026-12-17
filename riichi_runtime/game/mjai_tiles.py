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
"""MJAI tile names and events against the Mahjax tile ids and action slots.

Tiles use the shared 37 ids: the 34 types in MJAI order, then red 5m/5p/5s.
``call_action`` and ``kan_action`` read an MJAI event as the rules action it
commits; ``reaction`` writes a rules action of our own seat as the MJAI reaction
Akagi expects, from the seat's own hand and the public board (``SeatView``).
"""

from __future__ import annotations

from riichi_runtime.rules.errors import MahjongInputError

from collections import Counter
from dataclasses import dataclass
from typing import Sequence

from riichi_runtime.mahjax.red_mahjong.action import Action
from .table_rules import YONMA

TILE_NAMES = tuple(f"{number}{suit}" for suit in "mps" for number in range(1, 10)) + (
    "E", "S", "W", "N", "P", "F", "C", "5mr", "5pr", "5sr",
)
NUM_TILES = len(TILE_NAMES)
WINDS = "ESWN"
RED_OF_TYPE = {4: 34, 13: 35, 22: 36}
TYPE_OF_RED = {red: kind for kind, red in RED_OF_TYPE.items()}
KAN_BASE = NUM_TILES  # closed and added kans are actions 37..70, by tile type
NOOP = Action.NUM_ACTION
_TILE_IDS = {name: tile for tile, name in enumerate(TILE_NAMES)}


def tile_id(name: str) -> int:
    """The id of a face-up MJAI tile; ``?`` and unknown names are errors."""

    try:
        return _TILE_IDS[name]
    except (KeyError, TypeError):
        raise MahjongInputError(f"Not a face-up MJAI tile: {name!r}.") from None


def tile_type(tile: int) -> int:
    return TYPE_OF_RED.get(tile, tile)


def is_discard(action: int) -> bool:
    return 0 <= action < NUM_TILES or action == Action.TSUMOGIRI


def is_self_kan(action: int) -> bool:
    return KAN_BASE <= action < Action.TSUMOGIRI


def kan_action(tile: int) -> int:
    """The closed or added kan of ``tile``'s type; the seat's pon decides which."""

    return KAN_BASE + tile_type(tile)


def call_action(kind: str, called: int, consumed: Sequence[int]) -> int:
    """The claim a ``chi``, ``pon`` or ``daiminkan`` event commits.

    The red variants are the ones whose tiles from the hand include a red five;
    a red called tile is carried by the claim window, not by the action.
    """

    tiles = sorted(tile_type(tile) for tile in (called, *consumed))
    if kind in ("pon", "daiminkan"):
        count = 4 if kind == "daiminkan" else 3
        if len(tiles) != count or len(set(tiles)) != 1:
            raise MahjongInputError("A repeated-tile meld must name exactly its actual tiles.")
    elif kind == "chi" and (len(tiles) != 3 or tiles[0] >= 27 or tiles[0] // 9 != tiles[-1] // 9
                            or tiles != list(range(tiles[0], tiles[0] + 3))):
        raise MahjongInputError("A sequence meld must name exactly its three consecutive suited tiles.")
    red = any(tile in TYPE_OF_RED for tile in consumed)
    if kind == "daiminkan":
        return Action.OPEN_KAN
    if kind == "pon":
        return Action.PON_RED if red else Action.PON
    if kind != "chi" or len(consumed) != 2:
        raise MahjongInputError(f"Not a call: {kind!r} with {list(consumed)}.")
    # Where the called tile stands in the run: lowest, middle or highest.
    offset = tile_type(called) - min(tile_type(tile) for tile in consumed)
    position = {-1: 0, 1: 1, 2: 2}.get(offset)
    if position is None:
        raise MahjongInputError(f"Tiles {list(consumed)} do not make a run with {called}.")
    return Action.CHI_L + 2 * position + int(red)


@dataclass(frozen = True)
class SeatView:
    """What a seat's own reaction is written from."""

    seat: int
    hand: Sequence[int]  # [37] own concealed tiles by id
    drawn: int  # the tile just drawn, -1 after a call
    target: int  # the tile offered in the open claim window, -1 outside one
    source: int  # the seat that discarded or kanned it
    pon: Sequence[int]  # [34] the seat's pon record by tile type, 0 for none
    melds: Sequence[int]  # [4] the seat's melds as Mahjax packs them


def _held(view: SeatView, kind: int) -> list[int]:
    """The seat's concealed tiles of one type, plain ones first."""

    red = RED_OF_TYPE.get(kind)
    return [kind] * int(view.hand[kind]) + ([red] * int(view.hand[red]) if red is not None else [])


def consumed_tiles(action: int, view: SeatView) -> list[int]:
    """The tiles a call or kan takes from the seat's hand (an added kan: the pon's)."""

    if is_self_kan(action):
        kind = action - KAN_BASE
        pon = int(view.pon[kind])
        if not pon:
            return _held(view, kind)
        meld = int(view.melds[pon & 3])
        red = RED_OF_TYPE.get(kind)
        # The pon holds the red five if it was called on it or called with it.
        pon_holds_red = red is not None and bool((meld >> 15) & 1 or (meld & 127) == Action.PON_RED)
        return [red if pon_holds_red else kind, kind, kind]
    kind = tile_type(view.target)
    if action == Action.OPEN_KAN:
        return _held(view, kind)
    if action in (Action.PON, Action.PON_RED):
        return [RED_OF_TYPE[kind] if action == Action.PON_RED else kind, kind]
    if Action.CHI_L <= action <= Action.CHI_R_RED:
        position = (action - Action.CHI_L) // 2
        run = [kind - position + step for step in range(3) if step != position]
        if (action - Action.CHI_L) % 2:
            run = [RED_OF_TYPE.get(tile, tile) for tile in run]
        return run
    raise MahjongInputError(f"Action {action} takes no tiles from the hand.")


def discarded_tile(action: int, view: SeatView) -> int:
    return view.drawn if action == Action.TSUMOGIRI else action


def reaction(action: int, view: SeatView) -> dict:
    """The MJAI reaction of ``view.seat`` committing rules ``action``.

    A riichi is the bare declaration; the caller adds the tile it will discard.
    PASS and the placeholders are ``none``.
    """

    seat = view.seat
    names = lambda tiles: [TILE_NAMES[tile] for tile in tiles]
    if is_discard(action):
        return dict(type = "dahai", actor = seat, pai = TILE_NAMES[discarded_tile(action, view)],
                    tsumogiri = action == Action.TSUMOGIRI)
    if is_self_kan(action):
        kind = action - KAN_BASE
        consumed = consumed_tiles(action, view)
        if int(view.pon[kind]):
            return dict(type = "kakan", actor = seat, pai = TILE_NAMES[_held(view, kind)[0]],
                        consumed = names(consumed))
        return dict(type = "ankan", actor = seat, consumed = names(consumed))
    if action == Action.RIICHI:
        return dict(type = "reach", actor = seat)
    if action == Action.TSUMO:
        return dict(type = "hora", actor = seat, target = seat, pai = TILE_NAMES[view.drawn])
    if action == Action.RON:
        return dict(type = "hora", actor = seat, target = view.source, pai = TILE_NAMES[view.target])
    if action == Action.KYUUSHU:
        return dict(type = "ryukyoku")
    if action in (Action.PON, Action.PON_RED, Action.OPEN_KAN) or Action.CHI_L <= action <= Action.CHI_R_RED:
        kind = {Action.PON: "pon", Action.PON_RED: "pon", Action.OPEN_KAN: "daiminkan"}.get(action, "chi")
        return dict(type = kind, actor = seat, target = view.source, pai = TILE_NAMES[view.target],
                    consumed = names(consumed_tiles(action, view)))
    return dict(type = "none")


def same_event(option: dict, event: dict) -> bool:
    """Whether an option's event is the event the log played."""

    if option["type"] != event["type"] or option.get("actor") != event.get("actor"):
        return False
    kind = option["type"]
    if kind == "dahai":
        return option["pai"] == event["pai"] and option["tsumogiri"] == event["tsumogiri"]
    if kind in ("chi", "pon", "daiminkan"):
        return (option["pai"], sorted(option["consumed"]), option["target"]) == (event["pai"], sorted(event["consumed"]), event["target"])
    if kind == "ankan":
        return sorted(option["consumed"]) == sorted(event["consumed"])
    if kind == "kakan":
        return option["pai"] == event["pai"]
    if kind == "hora":
        return option["target"] == event["target"]
    return True


_LABELS = {
    Action.RIICHI: "Riichi", Action.TSUMO: "Tsumo", Action.RON: "Ron", Action.PON: "Pon",
    Action.PON_RED: "Pon", Action.OPEN_KAN: "Kan", Action.PASS: "Pass", Action.KYUUSHU: "Kyuushu kyuuhai",
}


def describe(action: int, view: SeatView) -> tuple[str, list[str]]:
    """``(label, tiles)`` of a candidate for Akagi's HUD card."""

    names = lambda tiles: [TILE_NAMES[tile] for tile in tiles]
    if is_discard(action):
        return "Discard", names([discarded_tile(action, view)])
    if is_self_kan(action):
        return "Kan", names(consumed_tiles(action, view))
    if Action.CHI_L <= action <= Action.CHI_R_RED:
        return "Chi", names(consumed_tiles(action, view) + [view.target])
    if action in (Action.PON, Action.PON_RED, Action.OPEN_KAN):
        return _LABELS[action], names(consumed_tiles(action, view) + [view.target])
    if action == Action.RON:
        return "Ron", names([view.target])
    if action == Action.TSUMO:
        return "Tsumo", names([view.drawn])
    return _LABELS.get(action, "None"), []


SEATS = YONMA.players
DORA_INDEX = 9
FIRST_HAND_INDEX = YONMA.first_hand
FIRST_DRAW_INDEX = FIRST_HAND_INDEX - 1


def full_wall() -> Counter:
    """Public tile inventory for the four-seat host."""

    return YONMA.inventory()


def table_reaction(event: dict) -> dict:
    """Match the table's reaction shape and closed-kan order (riichienv_adapter.action_event)."""
    if event["type"] == "ankan":
        return dict(event, consumed = sorted(event["consumed"], key = tile_id))
    if event["type"] == "ryukyoku":
        return dict(type = "ryukyoku", actor = event["actor"])
    return event


def rules_action(event: dict) -> int:
    """Translate the selected MJAI play into the seat protocol's rules vocabulary."""
    kind = event["type"]
    if kind == "dahai":
        return Action.TSUMOGIRI if event["tsumogiri"] else tile_id(event["pai"])
    if kind in ("pon", "chi", "daiminkan"):
        return call_action(kind, tile_id(event["pai"]), [tile_id(tile) for tile in event["consumed"]])
    if kind in ("ankan", "kakan"):
        return kan_action(tile_id(event["consumed"][0] if kind == "ankan" else event["pai"]))
    if kind == "hora":
        return Action.TSUMO if event["target"] == event["actor"] else Action.RON
    # North extraction follows the common actions, as in riichienv_adapter.action_id.
    return {"reach": Action.RIICHI, "kita": Action.NUM_ACTION, "none": Action.PASS, "ryukyoku": Action.KYUUSHU}[kind]
