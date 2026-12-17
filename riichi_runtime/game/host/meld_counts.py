# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
from __future__ import annotations

import numpy as np
from .meld import Meld
from .tile import Tile
from riichi_runtime.mahjax.red_mahjong.action import Action


def _one(idx, n = 37):
    return (np.arange(n) == idx).astype(np.int32)


def _meld_counts37(meld, hand_red, use_red):
    """A meld's tiles as (all tiles, tiles from the melder's hand), both by tile index.

    Leading axes batch melds; the final axis holds 37 physical tile ids.
    mjx's meld planes list every tile of the meld except a closed kan's, which shows
    as two plain copies (it stays menzen); ``hand_red`` is the added kan's red five
    from its own hand (``TokState.kan_hand_red``).
    """

    a = Meld.action(meld)[..., None]
    t = np.clip(Meld.target(meld), 0, 33)[..., None]
    empty = Meld.is_empty(meld)[..., None]
    hand_red = np.asarray(hand_red)[..., None]
    use_red = np.asarray(use_red)[..., None]
    five = Tile.is_tile_type_five(t)
    red_ix = Tile.to_red(t)
    t_red = Meld.is_target_red(meld)[..., None] != 0
    is_chi = Meld.is_chi(meld)[..., None]
    is_pon = Meld.is_pon(meld)[..., None]
    is_open_kan = a == Action.OPEN_KAN
    is_closed_kan = Meld.is_closed_kan(meld)[..., None]
    is_added_kan = Meld.is_added_kan(meld)[..., None]
    low = t - Meld._chi_index(a)
    run = sum(_one(np.clip(low + j, 0, 33), 37) for j in range(3))
    # A run holds at most one five; when the chi holds the red one (called or from
    # hand), that copy moves from the black index to the red one.
    five_black = sum(_one(np.clip(low + j, 0, 33)) * Tile.is_tile_type_five(low + j) for j in range(3))
    five_red = sum(_one(Tile.to_red(np.clip(low + j, 0, 33))) * Tile.is_tile_type_five(low + j) for j in range(3))
    chi_all = run + Meld.contains_red(meld)[..., None].astype(np.int32) * (five_red - five_black)
    chi_hand = chi_all - np.where(t_red, _one(red_ix), _one(t))
    pon_red = Meld.contains_red(meld)[..., None] & five & use_red
    pon_all = 3 * _one(t) + pon_red * (_one(red_ix) - _one(t))
    pon_hand = pon_all - np.where(t_red, _one(red_ix), _one(t))
    kan_red = five & use_red
    kan_all = 4 * _one(t) + kan_red * (_one(red_ix) - _one(t))
    open_kan_hand = kan_all - np.where(t_red, _one(red_ix), _one(t))
    added_hand = 3 * _one(t) + (hand_red & use_red) * (_one(red_ix) - _one(t))
    all37 = np.select(
        [is_chi, is_pon, is_open_kan | is_added_kan, is_closed_kan],
        [chi_all, pon_all, kan_all, 2 * _one(t)], np.zeros(37, np.int32),
    )
    hand37 = np.select(
        [is_chi, is_pon, is_open_kan, is_added_kan, is_closed_kan],
        [chi_hand, pon_hand, open_kan_hand, added_hand, kan_all], np.zeros(37, np.int32),
    )
    return np.where(empty, 0, all37), np.where(empty, 0, hand37)
