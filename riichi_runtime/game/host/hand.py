# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
"""Known-hand operations using Mahjax's exact shared completion kernel."""

from __future__ import annotations

from riichi_runtime.mahjax.red_mahjong.action import Action
import numpy as np
from .distance import waits
from .tile import Tile
ORPHANS = np.asarray((0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33))


class Hand:
    waits = staticmethod(waits)

    @staticmethod
    def to_34(hand):
        result = np.array(hand[:34])
        if hand.shape[0] == 37:
            result[[4, 13, 22]] += hand[34:]
        return result

    @staticmethod
    def add(hand, tile, x = 1):
        target = tile if len(hand) == 37 else Tile.to_tile_type(tile)
        return hand + (np.arange(len(hand)) == target).astype(hand.dtype) * np.asarray(x, hand.dtype)

    @staticmethod
    def tenpai_after_discard(hand):
        types = Hand.to_34(hand)
        result = np.zeros(34, dtype = bool)
        for tile in np.flatnonzero(types):
            candidate = np.array(types)
            candidate[tile] -= 1
            result[tile] = waits(candidate).any()
        return result

    @staticmethod
    def can_riichi(hand):
        return Hand.tenpai_after_discard(hand).any()

    @staticmethod
    def can_closed_kan_after_riichi(hand, tile, original_waits):
        types = Hand.to_34(hand)
        has_kan = (hand[tile] == 3 and hand[Tile.to_red(tile)] == 1) if Tile.is_tile_type_five(tile) else hand[tile] == 4
        if not has_kan:
            return False
        types[tile] = 0
        return np.array_equal(waits(types), original_waits)

    @staticmethod
    def can_kyuushu(hand):
        return (Hand.to_34(hand)[ORPHANS] > 0).sum() >= 9

    @staticmethod
    def _is_red_chi_action(action: np.ndarray) -> np.ndarray:
        return (action == Action.CHI_L_RED) | (action == Action.CHI_M_RED) | (action == Action.CHI_R_RED)

    @staticmethod
    def _chi_index(action: np.ndarray) -> np.ndarray:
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
    def has_red_of(hand: np.ndarray, tile_type: np.ndarray) -> np.ndarray:
        return np.where(Tile.is_tile_type_five(tile_type), hand[Tile.to_red(tile_type)] > 0, np.bool_(False))

    @staticmethod
    def can_no_red_pon(hand: np.ndarray, tile: np.ndarray) -> bool:
        tile_type = Tile.to_tile_type(tile)
        hand_nr = hand if hand.shape[0] == Tile.NUM_TILE_TYPE_WITH_RED else Hand.to_34(hand)
        return hand_nr[tile_type] >= 2

    @staticmethod
    def can_red_pon(hand: np.ndarray, tile: np.ndarray) -> bool:
        if hand.shape[0] != Tile.NUM_TILE_TYPE_WITH_RED:
            return np.bool_(False)
        tile_type = Tile.to_tile_type(tile)
        return Tile.is_tile_type_five(tile_type) & (hand[tile_type] > 0) & (hand[Tile.to_red(tile_type)] > 0)

    @staticmethod
    def can_open_kan(hand: np.ndarray, tile: np.ndarray) -> bool:
        tile_type = Tile.to_tile_type(tile)
        hand_34 = Hand.to_34(hand)
        if hand.shape[0] != Tile.NUM_TILE_TYPE_WITH_RED:
            return hand_34[tile_type] == 3
        return np.where(
            Tile.is_tile_type_five(tile_type),
            (hand[tile_type] == 3) | (hand[Tile.to_red(tile_type)] == 1) & (hand[tile_type] == 2),
            hand[tile_type] == 3
        )

    @staticmethod
    def sub(hand: np.ndarray, tile: np.ndarray, x: int = 1) -> np.ndarray:
        return Hand.add(hand, tile, -x)


    @staticmethod
    def chi(hand: np.ndarray, tile: np.ndarray, action: np.ndarray) -> np.ndarray:
        is_red_chi = Hand._is_red_chi_action(action)
        return np.where(is_red_chi, Hand.chi_red(hand, tile, action), Hand.chi_no_red(hand, tile, action))

    @staticmethod
    def chi_no_red(hand: np.ndarray, tile: np.ndarray, action: np.ndarray) -> np.ndarray:
        tile_type = Tile.to_tile_type(tile)
        chi_idx = Hand._chi_index(action)
        start = tile_type - chi_idx
        for d in range(3):
            i = start + d
            hand = np.where(i == tile_type, hand, Hand.sub(hand, i))
        return hand

    @staticmethod
    def chi_red(hand: np.ndarray, tile: np.ndarray, action: np.ndarray) -> np.ndarray:
        tile_type = Tile.to_tile_type(tile)
        chi_idx = Hand._chi_index(action)
        start = tile_type - chi_idx
        for d in range(3):
            i = start + d
            remove_tile = np.where(Hand.has_red_of(hand, i), Tile.to_red(i), i)
            hand = np.where(i == tile_type, hand, Hand.sub(hand, remove_tile))
        return hand

    @staticmethod
    def pon(hand: np.ndarray, tile: np.ndarray, action: np.ndarray) -> np.ndarray:
        is_red_pon = action == Action.PON_RED
        return np.where(is_red_pon, Hand.pon_red(hand, tile), Hand.pon_no_red(hand, tile))

    @staticmethod
    def pon_no_red(hand: np.ndarray, tile: np.ndarray) -> np.ndarray:
        tile_type = Tile.to_tile_type(tile)
        return Hand.sub(hand, tile_type, 2)

    @staticmethod
    def pon_red(hand: np.ndarray, tile: np.ndarray) -> np.ndarray:
        tile_type = Tile.to_tile_type(tile)
        hand = Hand.sub(hand, tile_type)
        return Hand.sub(hand, Tile.to_red(tile_type))

    @staticmethod
    def open_kan(hand: np.ndarray, tile: np.ndarray) -> np.ndarray:
        tile_type = Tile.to_tile_type(tile)
        if hand.shape[0] != Tile.NUM_TILE_TYPE_WITH_RED:
            return Hand.sub(hand, tile_type, 3)

        def _five_case() -> np.ndarray:
            return Hand.sub(hand, tile_type, 3) if Tile.is_tile_red(tile) else Hand.sub(Hand.sub(hand, tile_type, 2), Tile.to_red(tile_type)) if hand[Tile.to_red(tile_type)] > 0 else Hand.sub(hand, tile_type, 3)
        return _five_case() if Tile.is_tile_type_five(tile_type) else Hand.sub(hand, tile_type, 3)
