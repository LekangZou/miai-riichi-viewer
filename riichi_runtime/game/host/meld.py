# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
from __future__ import annotations

import numpy as np
Array = np.ndarray
from riichi_runtime.mahjax.red_mahjong.action import Action
from .tile import Tile
EMPTY_MELD = np.uint16(65535)


class Meld:

    @staticmethod
    def init(action: Array, target: Array, src: Array) -> Array:
        target_is_red = Tile.is_tile_red(target)
        target_tile_type = Tile.to_tile_type(target)
        return np.uint16(target_is_red) << 15 | np.uint16(src) << 13 | np.uint16(target_tile_type) << 7 | np.uint16(action)

    @staticmethod
    def empty() -> Array:
        return EMPTY_MELD

    @staticmethod
    def is_empty(meld: Array) -> bool:
        return meld == EMPTY_MELD

    @staticmethod
    def is_target_red(meld: Array) -> Array:
        return meld >> 15 & np.uint16(1) & ~Meld.is_empty(meld)

    @staticmethod
    def src(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        return np.where(is_emp, np.int32(-1), meld >> 13 & np.uint16(3))

    @staticmethod
    def target(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        return np.where(is_emp, np.int32(-1), meld >> 7 & np.uint16(63))

    @staticmethod
    def target_tile(meld: Array) -> Array:
        target = Meld.target(meld)
        return np.where(Meld.is_target_red(meld), Tile.to_red(target), target)

    @staticmethod
    def action(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        return np.where(is_emp, np.int32(-1), meld & np.uint16(127))

    @staticmethod
    def _chi_index(action: Array) -> Array:
        return np.where(
            (action == Action.CHI_L) | (action == Action.CHI_L_RED),
            np.int32(0),
            np.where(
                (action == Action.CHI_M) | (action == Action.CHI_M_RED),
                np.int32(1),
                np.where((action == Action.CHI_R) | (action == Action.CHI_R_RED), np.int32(2), np.int32(-1))
            )
        )

    @staticmethod
    def suited_pung(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        target = Meld.target(meld)
        is_pung = (action == Action.PON) | (action == Action.PON_RED) | (action == Action.OPEN_KAN) | Action.is_selfkan(action)
        is_suited_pon = is_pung & (target < 27) & ~is_emp
        return is_suited_pon.astype(np.int32) << target

    @staticmethod
    def chow(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        is_chi = Meld.is_chi(meld)
        pos = Meld.target(meld) - Meld._chi_index(action)
        pos = pos * is_chi.astype(np.int32)
        return is_chi.astype(np.int32) << pos

    @staticmethod
    def is_kan(meld: Array) -> bool:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        return ((action == Action.OPEN_KAN) | Action.is_selfkan(action)) & ~is_emp

    @staticmethod
    def is_closed_kan(meld: Array) -> bool:
        is_emp = Meld.is_empty(meld)
        src = Meld.src(meld)
        action = Meld.action(meld)
        return (src == 0) & Action.is_selfkan(action) & ~is_emp

    @staticmethod
    def is_added_kan(meld: Array) -> bool:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        return Action.is_selfkan(action) & (Meld.src(meld) != 0) & ~is_emp

    @staticmethod
    def is_chi(meld: Array) -> bool:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        return (
            (Action.CHI_L <= action) & (action <= Action.CHI_R) | (Action.CHI_L_RED <= action) & (action <= Action.CHI_R_RED)
        ) & ~is_emp

    @staticmethod
    def is_pon(meld: Array) -> bool:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        return ((action == Action.PON) | (action == Action.PON_RED)) & ~is_emp

    @staticmethod
    def is_outside(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        target = Meld.target(meld)
        action = Meld.action(meld)
        is_pon_or_kan = Meld.is_pon(meld) | (action == Action.OPEN_KAN) | Action.is_selfkan(action)
        num = target % 9
        return ((target >= 27) | (num == 0) | (num == 8)) & ~is_emp & is_pon_or_kan

    @staticmethod
    def has_outside(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        target = Meld.target(meld)
        action = Meld.action(meld)
        num = target % 9
        is_outside = Meld.is_outside(meld)
        chi_index = Meld._chi_index(action)
        for_chi_l = Meld.is_chi(meld) & (chi_index == 0) & ((num == 0) | (num == 6))
        for_chi_m = Meld.is_chi(meld) & (chi_index == 1) & ((num == 1) | (num == 7))
        for_chi_r = Meld.is_chi(meld) & (chi_index == 2) & ((num == 2) | (num == 8))
        return is_outside | for_chi_l | for_chi_m | for_chi_r | is_emp

    @staticmethod
    def fu(meld: Array) -> Array:
        is_emp = Meld.is_empty(meld)
        action = Meld.action(meld)
        base = Meld.is_pon(meld) * 2 + (action == Action.OPEN_KAN) * 8 + Action.is_selfkan(action) * 8 * (1 + (Meld.src(meld) == 0))
        base = base * ~is_emp
        return base * (1 + Meld.is_outside(meld))

    @staticmethod
    def contains_red(meld: Array) -> Array:
        action = Meld.action(meld)
        target = Meld.target(meld)
        red_kan = (action == Action.OPEN_KAN) | Action.is_selfkan(action)
        red_kan = red_kan & Tile.is_tile_type_five(target)
        red_chi = (action == Action.CHI_L_RED) | (action == Action.CHI_M_RED) | (action == Action.CHI_R_RED)
        return Meld.is_target_red(meld) | (action == Action.PON_RED) | red_chi | red_kan

    @staticmethod
    def exist_prohibitive_tile_type_after_chi(action: Array, target: Array) -> Array:
        chi_index = Meld._chi_index(action)
        target_tile_type = Tile.to_tile_type(target)
        is_chi = chi_index >= 0
        for_chi_l = (chi_index == 0) & is_chi & ~Tile.is_tile_type_seven(target_tile_type)
        for_chi_r = (chi_index == 2) & is_chi & ~Tile.is_tile_type_three(target_tile_type)
        return for_chi_l | for_chi_r

    @staticmethod
    def prohibitive_tile_type_after_chi(action: Array, target: Array) -> Array:
        chi_index = Meld._chi_index(action)
        target_tile_type = Tile.to_tile_type(target)
        for_chi_l = (chi_index == 0) & ~Tile.is_tile_type_seven(target_tile_type)
        for_chi_r = (chi_index == 2) & ~Tile.is_tile_type_three(target_tile_type)
        return np.int8(target_tile_type + 3) * for_chi_l + np.int8(target_tile_type - 3) * for_chi_r if Meld.exist_prohibitive_tile_type_after_chi(action, target) else np.int8(-1)
