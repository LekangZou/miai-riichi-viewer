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
"""Exact actor projection on NumPy, with only the viewer's private fields."""
from threading import RLock
from typing import NamedTuple

import numpy as np
from riichi_runtime.fields import ABSENT_ID
from riichi_runtime.rules import semantics as rules
from riichi_runtime.rules.reversal_math import reversal_classes
from riichi_runtime.rules.observation_contract import (
    HOST_ROW_TYPE, _HOST_SOURCE_SHAPES, _HOST_PROJECTION_INDICES, _HOST_PROJECTION_OFFSETS,
)
from riichi_runtime.mahjax.red_mahjong.action import Action
from .constants import DORA_ARRAY, TARGET_SCORE
from .tile import Tile, River
from .meld import Meld
from .meld_counts import _meld_counts37

_HOST_RED_IDS = np.asarray([34 if t == 4 else 35 if t == 13 else 36 if t == 22 else 0 for t in range(34)])
_HOST_FIVE_MASK = np.isin(np.arange(34), [4,13,22])
_HOST_TYPE_IDENTITY = np.eye(34,dtype = np.int32)
_HOST_RUN_OFFSETS = np.arange(3)
_HOST_SEATS = np.arange(4)
_HOST_VIEWS = np.arange(5)
_HOST_SCORE_SHIFTS = np.asarray([12,8,4,0])


class PublicMeldFeatures(NamedTuple):
    fields: np.ndarray
    hand_classes: np.ndarray
    physical_hand_counts: np.ndarray


class PublicMeldCache:
    """One immutable set of public meld features, owned by one seat's rules."""

    def __init__(self):
        self._key = None
        self._features = None
        self._lock = RLock()

    def read(self, melds, hand_red, use_red):
        key = (melds.tobytes(), hand_red.tobytes(), bool(use_red))
        with self._lock:
            if self._key == key:
                return self._features
            fields, hand_classes = _host_meld_fields(melds, hand_red, use_red)
            physical = _meld_counts37(melds, hand_red, use_red)[1].sum(axis = (0, 1), dtype = np.int32)
            features = PublicMeldFeatures(fields, hand_classes, physical)
            for values in features:
                values.flags.writeable = False
            self._key, self._features = key, features
            return features


def unpack_host_distances(values):
    return values[:374].reshape(34,11),values[374:]


def reward_tokens(reward):
    """Assignments' global categories (``[..., 4]`` -> flat): weight ``v`` is ``v - 1``, 0 is ``ABSENT_ID``."""
    reward = reward.astype(np.int32)
    return np.where(reward > 0, reward - 1, ABSENT_ID).reshape(-1)


def _wall_remaining(game):
    rs, pl = (game.round_state, game.players)
    draws = 83 - rs.next_deck_ix.astype(np.int32) + pl.n_kan.sum(dtype = np.int32)
    return 70 - draws


def _places(game):
    """Place of each seat by score, ties to the earlier starting seat."""
    score = game.round_state.score.astype(np.int32)
    start = game.round_state.init_wind.astype(np.int32)
    beats = (score[None, :] > score[:, None]) | (score[None, :] == score[:, None]) & (start[None, :] < start[:, None])
    return beats.sum(axis = 1, dtype = np.int32)


def _host_hand_classes(players, seat):
    """Read native hand ids into 34 ordinary-plus-five-times-red classes."""
    ordinary = players.hand_with_red[seat, :34].astype(np.int32)
    red = players.hand_with_red[seat, _HOST_RED_IDS].astype(np.int32) * _HOST_FIVE_MASK
    return ordinary + 5 * red


def _host_shown_hand_classes(lane):
    players = lane.game.players
    ordinary = np.where(lane.shown[:, None], players.hand_with_red[:, :34], 0).astype(np.int32)
    red = np.where(lane.shown[:, None], players.hand_with_red[:, _HOST_RED_IDS], 0).astype(np.int32) * _HOST_FIVE_MASK
    return ordinary + 5 * red


def _host_tile_classes(tile, red_value):
    """Convert one native tile id directly to its type-row class."""
    tile_type = Tile.to_tile_type(tile)
    return (HOST_ROW_TYPE == tile_type).astype(np.int32) * np.where(Tile.is_tile_red(tile), red_value, 1)


def _host_meld_fields(meld, hand_red, use_red):
    """Return meld classes and own-hand contributions, with meld axes batched."""
    action = Meld.action(meld)[..., None]
    target = np.clip(Meld.target(meld), 0, 33)
    target_row = _HOST_TYPE_IDENTITY[target]
    five = Tile.is_tile_type_five(target)[..., None]
    chi, pon, kan = (Meld.is_chi(meld)[..., None], Meld.is_pon(meld)[..., None], Meld.is_kan(meld)[..., None])
    closed = Meld.is_closed_kan(meld)[..., None]
    low = target[..., None] - Meld._chi_index(action)
    run = _HOST_TYPE_IDENTITY[np.clip(low + _HOST_RUN_OFFSETS, 0, 33)].sum(axis = -2, dtype = np.int32)
    contains_red = Meld.contains_red(meld)[..., None]
    use_red = np.asarray(use_red)[..., None]
    hand_red = np.asarray(hand_red)[..., None]
    chi_red = run * _HOST_FIVE_MASK * contains_red
    pon_red = target_row * (contains_red & five & use_red)
    kan_red = target_row * (five & use_red)
    counts = np.select([chi, pon, kan], [run, 3 * target_row, 4 * target_row], 0)
    red = np.select([chi, pon, kan], [chi_red, pon_red, kan_red], 0)
    fields = counts + 5 * red + closed * target_row
    claimed = target_row * (1 + 4 * (Meld.is_target_red(meld)[..., None] & five))
    hand = np.select(
        [chi, pon, action == Action.OPEN_KAN, Meld.is_added_kan(meld)[..., None], closed],
        [
            run + 4 * chi_red - claimed,
            3 * target_row + 4 * pon_red - claimed,
            4 * target_row + 4 * kan_red - claimed,
            target_row * (3 + 4 * (hand_red & use_red & five)),
            4 * target_row + 4 * kan_red
        ],
        0
    )
    empty = Meld.is_empty(meld)[..., None]
    return (np.where(empty, 0, fields), np.where(empty, 0, hand))


def _host_public_tables(lane, meld_features):
    """Public count classes without accessing hands, deck or ura indicators."""
    pl, rs = (lane.game.players, lane.game.round_state)
    melds, meld_hand = meld_features.fields, meld_features.hand_classes
    tiles, riichi, claimed, tsumogiri, *_ = River.decode_river(pl.river)
    tile_types = Tile.to_tile_type(tiles)
    red = Tile.is_tile_red(tiles)
    present = (tile_types[..., None] == HOST_ROW_TYPE) & (tiles >= 0)[..., None]
    counts = present.astype(np.int32) * (1 + 4 * red[..., None])
    discarded = counts.sum(axis = 1)
    drawn_discards = (counts * (tsumogiri != 0)[..., None]).sum(axis = 1)
    called_away = (counts * (claimed != 0)[..., None]).sum(axis = 1)
    riichi_tiles = present & (riichi != 0)[..., None]
    riichi_discard = (riichi_tiles & ~red[..., None]).any(axis = 1).astype(np.int32) + 2 * (riichi_tiles & red[..., None]).any(axis = 1)
    played = discarded + meld_hand.sum(axis = 1)
    kanner = int(np.clip(lane.focus, 0, 3))
    melds_k = pl.melds[kanner]
    active = np.arange(melds_k.shape[0]) < int(pl.meld_counts[kanner])
    claim_type = int(Tile.to_tile_type(lane.claim_tile))
    claim_is_closed_kan = claim_type >= 0 and bool(
        (active & Meld.is_closed_kan(melds_k) & (Meld.target(melds_k) == claim_type)).any()
    )
    closed_kan_step = (
        int(lane.phase) == rules.CLAIM_AFTER_KAN
        and claim_is_closed_kan
        and int(rs.n_kan_doras) > int(np.asarray(pl.n_kan).sum())
    )
    indicators = np.where(closed_kan_step & (_HOST_VIEWS == rs.n_kan_doras), -1, rs.dora_indicators)
    indicator_types = Tile.to_tile_type(indicators)
    indicator_rows = (indicator_types[:, None] == HOST_ROW_TYPE) & (indicators >= 0)[:, None]
    indicator_counts = (indicator_rows * (1 + 4 * Tile.is_tile_red(indicators)[:, None])).sum(axis = 0)
    multiplier = (
        (DORA_ARRAY[np.clip(indicator_types, 0, 33), None] == HOST_ROW_TYPE) & (indicators >= 0)[:, None]
    ).sum(axis = 0)
    full = 4 + 4 * (_HOST_FIVE_MASK & rs.use_red_fives).astype(np.int32)
    return {
        'called_away': called_away,
        'melds': melds,
        'tedashi': discarded - drawn_discards,
        'tsumogiri': drawn_discards,
        'discard_types': discarded > 0,
        'not_public': full - played.sum(axis = 0) - indicator_counts,
        'multiplier': multiplier,
        'riichi_discard': riichi_discard
    }


def _host_private_fields(lane, seat, public, cached, wait_masks):
    """Private fields for exactly one explicitly selected seat."""
    pl = lane.game.players
    hand = pl.hand[seat].astype(np.int32)
    structure, yaku = unpack_host_distances(cached)
    kind = (hand.sum() % 3 == 2).astype(np.int32)
    seen = public['discard_types'][seat]
    if wait_masks.shape != (35, 2) or wait_masks.dtype != np.uint32:
        raise ValueError('Private observations require 35 pairs of uint32 wait words.')
    bits = np.left_shift(np.uint32(1), np.arange(34, dtype = np.uint32) % 32)
    words = np.arange(34) // 32 == np.arange(2)[:, None]
    seen_words = (seen[None] * words * bits).sum(axis = -1, dtype = np.uint32)
    own_bits = words.T * bits[:, None]
    discard_furiten = (wait_masks[:34] & (seen_words[None] | own_bits) != 0).any(axis = -1)
    pre_draw_furiten = (wait_masks[34] & seen_words != 0).any()
    furiten = np.where(kind == 0, pre_draw_furiten, discard_furiten) | pl.furiten_by_pass[seat]
    possible = structure[:, 0] >= 0
    furiten = np.where(possible, kind * 2 + furiten.astype(np.int32), ABSENT_ID)
    permanent = pl.furiten_by_pass[seat] & (pl.riichi[seat] | pl.riichi_declared[seat])
    furiten_kind = np.select([permanent, pl.furiten_by_pass[seat], pl.furiten_by_discard[seat]], [3, 2, 1], 0)
    can_riichi = (lane.phase == rules.TURN) & (lane.focus == seat) & ~pl.riichi[seat] & ~pl.riichi_declared[seat] & pl.is_hand_concealed[seat] & (lane.game.round_state.score[seat] >= 10) & (_wall_remaining(lane.game) >= 4) & (kind == 1) & ((wait_masks[:34] != 0).any(axis = -1) & (hand > 0)).any()
    return (
        _host_hand_classes(pl, seat),
        structure,
        furiten,
        yaku,
        furiten_kind,
        can_riichi,
        reward_tokens(lane.reward[seat])
    )


def _host_meld_cues(lane, public):
    pl, rs = (lane.game.players, lane.game.round_state)
    melds = public['melds']
    red = (melds >= 6).astype(np.int32)
    categories = melds - 5 * red
    counts = np.where(categories == 5, 4, categories).sum(axis = 1)
    suits = (counts[:, :27].reshape(4, 3, 9) > 0).any(axis = -1)
    honors = (counts[:, 27:] > 0).any(axis = -1)
    suit = np.argmax(suits, axis = -1)
    suit_kind = np.select(
        [pl.meld_counts == 0, suits.sum(axis = -1) == 0, suits.sum(axis = -1) == 1],
        [0, 8, 2 + 2 * suit + honors],
        1
    )
    simples = ((counts == 0) | (HOST_ROW_TYPE < 27) & (HOST_ROW_TYPE % 9 != 0) & (HOST_ROW_TYPE % 9 != 8)).all(axis = -1)
    active = _HOST_SEATS[None] < pl.meld_counts[:, None]
    chi = Meld.is_chi(pl.melds)
    pungs = (~active | ~chi).all(axis = -1)
    target = Meld.target(pl.melds)
    value = (target >= 31).astype(np.int32) + (target == 27 + rs.seat_wind[:, None]) + (target == 27 + rs.round.astype(np.int32) // 4)
    yakuhai = (value * active * ~chi).sum(axis = -1)
    dora = (counts * public['multiplier']).sum(axis = -1) + red.sum(axis = (1, 2))
    return np.stack([suit_kind, simples, pungs, yakuhai, dora, pl.has_nagashi_mangan], axis = -1).astype(np.int32)


def _host_source_buffer(lane, tracker, private, public, unseen):
    pl, rs = (lane.game.players, lane.game.round_state)
    hand, structure, furiten, yaku, furiten_kind, can_riichi, reward = private
    drawn = _host_tile_classes(rs.last_draw, 2) * (lane.phase == rules.TURN)
    draw_visible = (_HOST_VIEWS == lane.focus) | (_HOST_VIEWS == 4)
    size_kind = (lane.phase == rules.TURN) & (_HOST_SEATS == lane.focus) | (lane.ended == rules.END_TSUMO) & lane.shown
    riichi = np.where(pl.riichi | pl.riichi_declared, 1 + pl.double_riichi.astype(np.int32), 0)
    win_end = (lane.ended == rules.END_RON) | (lane.ended == rules.END_TSUMO)
    rnd, wall = (rs.round.astype(np.int32), _wall_remaining(lane.game))
    kans = (Meld.is_kan(pl.melds) & (_HOST_SEATS < pl.meld_counts[:, None])).sum(axis = -1, dtype = np.int32)
    register = np.stack(
        [
            np.minimum(rnd // 4, 3),
            rnd % 4,
            np.minimum(rs.honba, 15),
            np.minimum(rs.kyotaku.astype(np.int32), 15),
            np.clip(wall // 4, 0, 17),
            wall % 4,
            lane.phase,
            lane.focus,
            lane.turn_kind,
            rs.is_haitei,
            kans.sum(),
            (rnd >= rs.round_limit) & (rs.score.max() < TARGET_SCORE),
            (rs.round_limit == 3),
            lane.ended
        ]
    )
    focus = np.where(_HOST_VIEWS == 4, lane.focus, (lane.focus - np.minimum(_HOST_VIEWS, 3)) % 4)
    shown = _host_shown_hand_classes(lane)
    revealed = shown + ((lane.ended == rules.END_RON) & lane.shown)[:, None] * _host_tile_classes(lane.won_tile, 5)
    sources = (
        public['called_away'],
        hand,
        tracker.passed,
        structure,
        furiten,
        public['melds'],
        public['tedashi'],
        public['tsumogiri'],
        tracker.after_riichi,
        tracker.since_discard,
        revealed,
        draw_visible[:, None] * drawn,
        _host_tile_classes(lane.claim_tile, 2),
        unseen,
        public['not_public'],
        public['multiplier'],
        _host_tile_classes(lane.won_tile, 2),
        rs.init_wind,
        rs.seat_wind,
        _HOST_SEATS == rs.dealer,
        np.maximum(rs.score.astype(np.int32), 0)[:, None] >> _HOST_SCORE_SHIFTS & 15,
        _places(lane.game),
        riichi,
        pl.ippatsu,
        pl.is_hand_concealed,
        pl.meld_counts,
        kans,
        np.minimum(pl.discard_counts.astype(np.int32) // 4, 8),
        size_kind,
        _host_meld_cues(lane, public),
        reversal_classes(rs.score, rs.dealer, rs.honba, rs.kyotaku, rs.init_wind).reshape(4, 9),
        yaku,
        furiten_kind,
        can_riichi,
        reward,
        np.where(lane.shown, np.where(win_end, 1, 2), 0),
        register,
        focus,
        public['riichi_discard']
    )
    for value, (name, shape) in zip(sources, _HOST_SOURCE_SHAPES, strict = True):
        if value.shape != shape:
            raise ValueError(f'{name} source has shape {value.shape}, expected {shape}.')
    return np.concatenate(
        (
            np.asarray([ABSENT_ID],dtype = np.int32),
            *(value.astype(np.int32).reshape(-1) for value in sources)
        )
    )


def _host_gather_tokens(source, indices):
    categories = source[indices]
    return np.where(categories >= 0, categories + _HOST_PROJECTION_OFFSETS, ABSENT_ID)


def project_actor_observation(lane, viewer, tracker, distances, wait_masks, meld_features):
    """Viewer's field ids [39,HOST_NUM_SLOTS], reading only that seat's packed cache."""
    viewer = np.asarray(viewer, dtype = np.int32)
    public = _host_public_tables(lane, meld_features)
    own = _host_private_fields(lane, viewer, public, distances, wait_masks)
    private = tuple((np.broadcast_to(value, (4,) + value.shape) for value in own))
    shown = _host_shown_hand_classes(lane)
    others_shown = shown.sum(axis = 0) - shown[viewer]
    unseen = public['not_public'] - own[0] - others_shown
    source = _host_source_buffer(lane, tracker, private, public, np.broadcast_to(unseen, (5, 34)))
    return _host_gather_tokens(source, _HOST_PROJECTION_INDICES[viewer])
