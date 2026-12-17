# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
from __future__ import annotations

import numpy as np
from .updates import set_at
Array = np.ndarray
from riichi_runtime.mahjax.red_mahjong.action import Action
RED_FIVE_TILE_TYPES = (4, 13, 22)
RED_FIVE_TILE_IDS = (16, 52, 88)


class Tile:
    """
    tile_id: physical identity in the 136-id universe (a table may omit ids)
    tile_type: tile type (0-33) refer to mjx
    tile: local tile index (0-36) where 34..36 are red 5m/5p/5s
    """
    NUM_TILE_ID = 136
    NUM_TILE_TYPE = 34
    NUM_TILE_TYPE_WITH_RED = 37
    BLACK_FIVE = {'m': 4, 'p': 13, 's': 22}
    RED_FIVE = {'m': 34, 'p': 35, 's': 36}
    _from_tile_id = (np.arange(136, dtype = np.int32) // 4).astype(np.int8)
    _from_tile_id = set_at(
        _from_tile_id,
        np.array(RED_FIVE_TILE_IDS, dtype = np.int32),
        np.array([RED_FIVE['m'], RED_FIVE['p'], RED_FIVE['s']], dtype = np.int8)
    )
    FROM_TILE_ID_TO_TILE = _from_tile_id

    @staticmethod
    def from_tile_id_to_tile(tile_id: Array) -> Array:
        return Tile.FROM_TILE_ID_TO_TILE[tile_id]

    @staticmethod
    def is_tile_red(tile: Array) -> Array:
        return tile >= Tile.NUM_TILE_TYPE

    @staticmethod
    def to_tile_type(tile: Array) -> Array:
        tile = np.asarray(tile, dtype = np.int32)
        return np.where(
            tile == Tile.RED_FIVE['m'],
            Tile.BLACK_FIVE['m'],
            np.where(
                tile == Tile.RED_FIVE['p'],
                Tile.BLACK_FIVE['p'],
                np.where(tile == Tile.RED_FIVE['s'], Tile.BLACK_FIVE['s'], tile)
            )
        ).astype(np.int32)

    @staticmethod
    def to_red(tile_type: Array) -> Array:
        tile_type = np.asarray(tile_type, dtype = np.int32)
        return np.where(
            tile_type == Tile.BLACK_FIVE['m'],
            Tile.RED_FIVE['m'],
            np.where(
                tile_type == Tile.BLACK_FIVE['p'],
                Tile.RED_FIVE['p'],
                np.where(tile_type == Tile.BLACK_FIVE['s'], Tile.RED_FIVE['s'], tile_type)
            )
        ).astype(np.int32)

    @staticmethod
    def is_tile_type_five(tile_type: Array) -> Array:
        tile_type = np.asarray(tile_type, dtype = np.int32)
        return (tile_type == RED_FIVE_TILE_TYPES[0]) | (tile_type == RED_FIVE_TILE_TYPES[1]) | (tile_type == RED_FIVE_TILE_TYPES[2])

    @staticmethod
    def is_tile_type_seven(tile_type: Array) -> bool:
        tile_type = Tile.to_tile_type(tile_type)
        return (tile_type % 9 == 6) & (tile_type < 27)

    @staticmethod
    def is_tile_type_three(tile_type: Array) -> bool:
        tile_type = Tile.to_tile_type(tile_type)
        return (tile_type % 9 == 2) & (tile_type < 27)

    @staticmethod
    def is_tile_four_wind(tile: Array) -> bool:
        tile_type = Tile.to_tile_type(tile)
        return (27 <= tile_type) & (tile_type < 31)

    @staticmethod
    def is_yaochu(tile: Array) -> Array:
        tile_type = Tile.to_tile_type(tile)
        num = tile_type % 9
        return (tile_type >= 27) | (num == 0) | (num == 8)
TILE_MASK = np.uint16(63)
BIT_RIICHI = np.uint16(1 << 6)
BIT_GRAY = np.uint16(1 << 7)
BIT_TSUMOGIRI = np.uint16(1 << 8)
SRC_SHIFT = 9
MT_SHIFT = 11
SRC_MASK = np.uint16(3 << SRC_SHIFT)
MT_MASK = np.uint16(7 << MT_SHIFT)
EMPTY_RIVER = np.uint16(65535)


class River:

    @staticmethod
    def add_discard(
        river: Array,
        tile: Array,
        player: Array,
        idx: Array,
        is_tsumogiri: bool,
        is_riichi: bool
    ) -> Array:
        tile_u16 = np.uint16(tile) & TILE_MASK
        tile_u16 = tile_u16 | BIT_TSUMOGIRI * np.uint16(is_tsumogiri)
        tile_u16 = tile_u16 | BIT_RIICHI * np.uint16(is_riichi)
        tile_u16 = tile_u16 | BIT_GRAY * np.uint16(False)
        tile_u16 = tile_u16 | (np.uint16(0) & np.uint16(3)) << SRC_SHIFT
        tile_u16 = tile_u16 | (np.uint16(0) & np.uint16(7)) << MT_SHIFT
        return set_at(river, (player, idx), tile_u16)

    @staticmethod
    def add_meld(river: Array, action: Array, player: Array, idx: Array, src: Array) -> Array:
        tile_u16 = river[player, idx]
        meld_type = np.where(
            (action == Action.PON) | (action == Action.PON_RED),
            np.uint16(1),
            np.where(
                action == Action.OPEN_KAN,
                np.uint16(2),
                np.where(
                    (action == Action.CHI_L) | (action == Action.CHI_L_RED),
                    np.uint16(3),
                    np.where(
                        (action == Action.CHI_M) | (action == Action.CHI_M_RED),
                        np.uint16(4),
                        np.where((action == Action.CHI_R) | (action == Action.CHI_R_RED), np.uint16(5), np.uint16(0))
                    )
                )
            )
        )
        tile_u16 = tile_u16 & ~BIT_GRAY
        tile_u16 = tile_u16 & ~SRC_MASK
        tile_u16 = tile_u16 & ~MT_MASK
        tile_u16 = tile_u16 | BIT_GRAY
        tile_u16 = tile_u16 | (np.uint16(src) & np.uint16(3)) << SRC_SHIFT
        tile_u16 = tile_u16 | (meld_type & np.uint16(7)) << MT_SHIFT
        return set_at(river, (player, idx), tile_u16)

    @staticmethod
    def decode_river(river: Array) -> Array:
        empty = river == EMPTY_RIVER
        tile = (river & TILE_MASK).astype(np.int32)
        riichi = river & BIT_RIICHI != 0
        gray = river & BIT_GRAY != 0
        tsumogiri = river & BIT_TSUMOGIRI != 0
        src = ((river & SRC_MASK) >> SRC_SHIFT).astype(np.int32)
        meld_type = ((river & MT_MASK) >> MT_SHIFT).astype(np.int32)
        tile = np.where(empty, -1, tile)
        riichi_i = np.where(empty, 0, riichi.astype(np.int32))
        gray_i = np.where(empty, 0, gray.astype(np.int32))
        tsumog_i = np.where(empty, 0, tsumogiri.astype(np.int32))
        src_i = np.where(empty, 0, src)
        mt_i = np.where(empty, 0, meld_type)
        return np.stack([tile, riichi_i, gray_i, tsumog_i, src_i, mt_i], axis = 0)

    @staticmethod
    def decode_tile(river: Array) -> Array:
        empty = river == EMPTY_RIVER
        tile = (river & TILE_MASK).astype(np.int32)
        return np.where(empty, -1, tile)
