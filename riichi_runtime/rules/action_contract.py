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
"""Type-indexed actions for ``the Riichi action vocabulary``.

Ids 0..509 are ``tile_type * 15 + family`` on the 34 Mahjax tile types.
Families are tedashi, red tedashi, tsumogiri, kan, tsumo, ron, pon, pon with
own red, open kan, chi low, chi middle, chi high, chi low with own red,
chi middle with own red and chi high with own red. Ids 510..514 are riichi,
pass, kyuushu, dummy and NOOP.

Discards distinguish ordinary and red copies through their family. Closed
and added kans use their type row. Tsumogiri and tsumo use the drawn type,
and ron and calls use the claimed type. Translation reads public registers.

Every legal Mahjax action has one vocabulary action and inverse. Several
tedashi tiles and kan types may be legal together. The other tile families
each have at most one legal type row. Shared array translators accept scalar
or array ids and return -1 for an out-of-range or state-inconsistent id.
Legality is supplied separately by the mask.
"""

from __future__ import annotations

import numpy as np

from riichi_runtime.mahjax.red_mahjong.action import Action
from riichi_runtime.rules.tile_identity import RED_FIVE, BLACK_FIVE
from riichi_runtime.rules.layout import FOUR_PLAYER_LAYOUT


VERSION = "host"
NUM_TILE_KEYS = 34
NUM_TILE_FAMILIES = 15
TEDASHI, TEDASHI_RED, TSUMOGIRI, KAN, TSUMO, RON, PON, PON_RED, OPEN_KAN = range(9)
CHI_LOW, CHI_MIDDLE, CHI_HIGH, CHI_LOW_RED, CHI_MIDDLE_RED, CHI_HIGH_RED = range(9, 15)
RIICHI, PASS, KYUUSHU, DUMMY, NOOP = range(510, 515)
NUM_ACTIONS = 515
MAHJAX_NOOP = Action.NUM_ACTION
NUM_MAHJAX_ACTIONS = MAHJAX_NOOP + 1

class TileActionContract:
    """Host/device array translation over one static riichi tile layout."""

    def __init__(self, layout, native_actions, *, kita_action = None):
        self.NUM_TILE_KEYS = len(layout.tile_types)
        self.NUM_TILE_FAMILIES = layout.tile_families
        self.RIICHI = self.NUM_TILE_KEYS * self.NUM_TILE_FAMILIES
        self.NUM_ACTIONS = self.RIICHI + 5
        self.MAHJAX_NOOP = native_actions
        self.NUM_MAHJAX_ACTIONS = native_actions + 1
        claims = (Action.RON, Action.PON, Action.PON_RED, Action.OPEN_KAN)
        families = (RON, PON, PON_RED, OPEN_KAN)
        if not layout.kita:
            claims += (Action.CHI_L, Action.CHI_M, Action.CHI_R, Action.CHI_L_RED, Action.CHI_M_RED, Action.CHI_R_RED)
            families += (CHI_LOW, CHI_MIDDLE, CHI_HIGH, CHI_LOW_RED, CHI_MIDDLE_RED, CHI_HIGH_RED)
        globals_ = (Action.RIICHI, Action.PASS, Action.KYUUSHU, Action.DUMMY, self.MAHJAX_NOOP)
        types = np.asarray(layout.tile_types, dtype = np.int32)
        self._rows = np.full(34, -1, dtype = np.int32)
        self._rows[types] = np.arange(self.NUM_TILE_KEYS)
        red = np.full(34, -1, dtype = np.int32)
        red[[4, 13, 22]] = [34, 35, 36]
        native = np.broadcast_to(
            np.asarray((0, 0, Action.TSUMOGIRI, 0, Action.TSUMO, *claims,
                        *((kita_action,) if layout.kita else ())), np.int32),
            (self.NUM_TILE_KEYS, self.NUM_TILE_FAMILIES),
        ).copy()
        native[:, TEDASHI], native[:, TEDASHI_RED], native[:, KAN] = types, red[types], 37 + types
        self._native_actions = np.concatenate((native.reshape(-1), globals_)).astype(np.int32)
        self._native_map = np.full(self.NUM_MAHJAX_ACTIONS, -1, dtype = np.int32)
        discard_types = np.arange(37, dtype = np.int32)
        for suit, red_id in RED_FIVE.items():
            discard_types[red_id] = BLACK_FIVE[suit]
        discard_rows = self._rows[discard_types]
        self._native_map[:37] = np.where(discard_rows >= 0, discard_rows * self.NUM_TILE_FAMILIES
                                        + np.where(np.arange(37) < 34, TEDASHI, TEDASHI_RED), -1)
        self._native_map[37:71] = np.where(self._rows >= 0, self._rows * self.NUM_TILE_FAMILIES + KAN, -1)
        self._native_map[np.asarray(globals_)] = np.arange(self.RIICHI, self.NUM_ACTIONS)
        if layout.kita:
            self._native_map[kita_action] = self._rows[30] * self.NUM_TILE_FAMILIES + 9
        self._draw_families = np.full(self.NUM_MAHJAX_ACTIONS, -1, dtype = np.int32)
        self._draw_families[[Action.TSUMOGIRI, Action.TSUMO]] = [TSUMOGIRI, TSUMO]
        self._claim_families = np.full(self.NUM_MAHJAX_ACTIONS, -1, dtype = np.int32)
        self._claim_families[np.asarray(claims)] = families

    def mahjax_action_map(self, lane, seat: np.ndarray | int, *, array_module = np) -> np.ndarray:
        """Map all 88 native ids, including NOOP, to this seat's vocabulary ids."""

        del seat
        xp = array_module
        drawn = xp.asarray(lane.game.round_state.last_draw, dtype = xp.int32)
        target = xp.asarray(lane.game.round_state.target, dtype = xp.int32)
        for suit, red in RED_FIVE.items():
            drawn = xp.where(drawn == red, BLACK_FIVE[suit], drawn)
            target = xp.where(target == red, BLACK_FIVE[suit], target)
        drawn = xp.where((drawn >= 0) & (drawn < 34), xp.asarray(self._rows)[xp.clip(drawn, 0, 33)], -1)
        target = xp.where((target >= 0) & (target < 34), xp.asarray(self._rows)[xp.clip(target, 0, 33)], -1)
        draw_families, claim_families = xp.asarray(self._draw_families), xp.asarray(self._claim_families)
        return xp.where(
            draw_families >= 0,
            xp.where((drawn >= 0) & (drawn < self.NUM_TILE_KEYS), drawn * self.NUM_TILE_FAMILIES + draw_families, -1),
            xp.where(claim_families >= 0,
                     xp.where((target >= 0) & (target < self.NUM_TILE_KEYS), target * self.NUM_TILE_FAMILIES + claim_families, -1),
                     xp.asarray(self._native_map)),
        )

    def mahjax_to_vocabulary(self, lane, seat: np.ndarray | int, action: np.ndarray | int, *, array_module = np) -> np.ndarray:
        """Translate native ids using the lane before the action is committed."""

        xp = array_module
        action = xp.asarray(action, xp.int32)
        mapped = xp.take(self.mahjax_action_map(lane, seat, array_module = xp), xp.clip(action, 0, self.NUM_MAHJAX_ACTIONS - 1))
        return xp.where((action >= 0) & (action < self.NUM_MAHJAX_ACTIONS), mapped, -1)

    def vocabulary_to_mahjax(self, lane, seat: np.ndarray | int, action: np.ndarray | int, *, array_module = np) -> np.ndarray:
        """Translate vocabulary ids, rejecting keys inconsistent with this state."""

        xp = array_module
        action = xp.asarray(action, xp.int32)
        native = xp.take(xp.asarray(self._native_actions), xp.clip(action, 0, self.NUM_ACTIONS - 1))
        mapped = xp.take(self.mahjax_action_map(lane, seat, array_module = xp), xp.clip(native, 0, self.NUM_MAHJAX_ACTIONS - 1))
        return xp.where((action >= 0) & (action < self.NUM_ACTIONS) & (native >= 0) & (mapped == action), native, -1)

    def vocabulary_mask(self, lane, seat: np.ndarray | int, legal: np.ndarray, *, array_module = np) -> np.ndarray:
        """Translate one native 88-action legal mask, preserving every legal choice."""

        if legal.shape != (self.NUM_MAHJAX_ACTIONS,):
            raise ValueError(f"A native legal mask has {self.NUM_MAHJAX_ACTIONS} entries, including NOOP.")
        mapping = self.mahjax_action_map(lane, seat, array_module = array_module)
        if array_module is np:
            result = np.zeros(self.NUM_ACTIONS, dtype = bool)
            valid = mapping >= 0
            np.logical_or.at(result, mapping[valid], np.asarray(legal)[valid])
            return result
        indices = array_module.where(mapping >= 0, mapping, self.NUM_ACTIONS)
        return array_module.zeros(self.NUM_ACTIONS, dtype = array_module.bool_).at[indices].max(legal, mode = "drop")


DEFAULT_ACTION_CONTRACT = TileActionContract(FOUR_PLAYER_LAYOUT, Action.NUM_ACTION)


def mahjax_action_map(lane, seat, *, array_module = np):
    return DEFAULT_ACTION_CONTRACT.mahjax_action_map(lane, seat, array_module = array_module)


def mahjax_to_vocabulary(lane, seat, action, *, array_module = np):
    return DEFAULT_ACTION_CONTRACT.mahjax_to_vocabulary(lane, seat, action, array_module = array_module)


def vocabulary_to_mahjax(lane, seat, action, *, array_module = np):
    return DEFAULT_ACTION_CONTRACT.vocabulary_to_mahjax(lane, seat, action, array_module = array_module)


def vocabulary_mask(lane, seat, legal, *, array_module = np):
    return DEFAULT_ACTION_CONTRACT.vocabulary_mask(lane, seat, legal, array_module = array_module)
