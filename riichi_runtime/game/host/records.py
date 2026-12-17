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
"""Observed discard, riichi and pass records; no full-world execution."""
from __future__ import annotations
import numpy as np
from riichi_runtime.rules.semantics import (
    TURN, CLAIM_AFTER_DISCARD, CLAIM_AFTER_KAN, HAND_END, NUM_PHASES, END_NONE, END_RON, END_TSUMO, END_EXHAUSTIVE, END_NAGASHI, END_FOUR_RIICHIS, END_THREE_RONS, END_FOUR_KANS, END_FOUR_WINDS, END_KYUUSHU, NUM_END_KINDS, TURN_NONE, TURN_DRAW, TURN_RINSHAN, TURN_CALL, TURN_RIICHI, NUM_TURN_KINDS, RiichiTracker, SafetyTracker
)
from riichi_runtime.mahjax.red_mahjong.action import Action
from .tile import Tile
from .meld import Meld
from .updates import set_at, add_at
NUM_PLAYERS, NUM_TILE_TYPES, NUM_TILES = 4,34,37
_HOST_PLAYER_IDS = np.arange(4)
_HOST_TILE_TYPES = np.arange(34)


def empty_host_tracker() -> SafetyTracker:
    return SafetyTracker(*(np.zeros((NUM_PLAYERS, NUM_TILE_TYPES), dtype = np.bool_) for _ in range(3)))


def update_host_tracker(tracker: SafetyTracker, before: object, after: object, hand_started: np.ndarray) -> SafetyTracker:
    """Update after a rules step/redeal; the caller marks every new hand.

    A declaration's ensuing discard counts as after riichi. The last own
    discard starts a fresh since-discard interval, excluding that discard.
    A pass lasts to the next own draw, independently of permanent furiten.
    """
    hand_started = np.asarray(hand_started, dtype = np.bool_)
    old, new = (before.game.players, after.game.players)
    advanced = new.discard_counts > old.discard_counts
    index = np.clip(new.discard_counts.astype(np.int32) - 1, 0, new.river.shape[-1] - 1)
    tiles = Tile.to_tile_type(new.river[_HOST_PLAYER_IDS, index] & np.uint16(63))
    discarded = (tiles[:, None] == _HOST_TILE_TYPES) & advanced[:, None] & ~hand_started
    any_discard = discarded.any(axis = 0)
    riichi = old.riichi | old.riichi_declared
    after_riichi = tracker.after_riichi | riichi[:, None] & any_discard[None]
    since = (tracker.since_discard | any_discard[None]) & ~advanced[:, None]
    drew = (after.phase == TURN) & ((after.turn_kind == TURN_DRAW) | (after.turn_kind == TURN_RINSHAN)) & (before.phase != TURN) & (_HOST_PLAYER_IDS == after.focus)
    passed_tile = Tile.to_tile_type(after.passed_tile)
    passed = tracker.passed | after.passed[:, None] & (_HOST_TILE_TYPES == passed_tile)[None]
    passed = passed & ~drew[:, None]
    return SafetyTracker(*(value & ~hand_started for value in (after_riichi, since, passed)))


def empty_tracker() -> RiichiTracker:
    return RiichiTracker(
        pre_riichi = np.zeros((NUM_PLAYERS, NUM_TILE_TYPES), dtype = np.bool_),
        after_riichi = np.zeros((NUM_PLAYERS, NUM_TILE_TYPES), dtype = np.bool_),
        kan_hand_red = np.zeros((NUM_PLAYERS, 4), dtype = np.bool_)
    )


def _update_tracker(
    tracker: RiichiTracker,
    before: object,
    action: np.ndarray,
    seat: np.ndarray,
    live: np.ndarray
) -> RiichiTracker:
    """``tokenizer.update``'s after-riichi and added-kan records for one action."""
    players = before.players
    tile_types = np.arange(NUM_TILE_TYPES)
    is_discard = live & ((action < NUM_TILES) | (action == Action.TSUMOGIRI))
    discarded = Tile.to_tile_type(
        np.where(action == Action.TSUMOGIRI, before.round_state.last_draw, action).astype(np.int32)
    )
    discard_onehot = (tile_types == discarded) & is_discard
    in_riichi = players.riichi | players.riichi_declared
    after = tracker.after_riichi | in_riichi[:, None] & discard_onehot[None, :]
    pre = set_at(tracker.pre_riichi, seat, tracker.pre_riichi[seat] | discard_onehot & ~in_riichi[seat])
    declares = live & (action == Action.RIICHI)
    after = set_at(after, seat, after[seat] | pre[seat] & declares)
    is_self_kan = live & (action >= NUM_TILES) & (action < Action.TSUMOGIRI)
    kan_type = np.clip(action - NUM_TILES, 0, NUM_TILE_TYPES - 1)
    after = set_at(after, seat, after[seat] | (tile_types == kan_type) & is_self_kan & in_riichi[seat])
    pon = players.pon[seat, kan_type]
    is_added_kan = is_self_kan & (pon != 0)
    red_added = players.hand_with_red[seat, Tile.to_red(kan_type)] > 0
    pon_meld = players.melds[seat, pon & 3]
    hand_red = (red_added | (Meld.action(pon_meld) == Action.PON_RED)) & Tile.is_tile_type_five(kan_type)
    kan_hand_red = set_at(
        tracker.kan_hand_red,
        (seat, pon & 3),
        np.where(is_added_kan, hand_red, tracker.kan_hand_red[seat, pon & 3])
    )
    return RiichiTracker(pre_riichi = pre, after_riichi = after, kan_hand_red = kan_hand_red)
