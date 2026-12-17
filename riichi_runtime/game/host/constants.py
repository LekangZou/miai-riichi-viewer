# Modified for the Riichi runtime: package namespace and repository formatting.
# See NOTICE for source attribution and omitted non-rule APIs.
from __future__ import annotations

from typing import Final

import numpy as np

from riichi_runtime.mahjax.red_mahjong.action import Action

ENV_ID: Final[str] = "red_mahjong"
NUM_PLAYERS: Final[int] = 4
NUM_TILE_TYPES: Final[int] = 34
NUM_TILE_TYPES_WITH_RED: Final[int] = 37
NUM_PHYSICAL_TILES: Final[int] = 136
COPIES_PER_TILE: Final[int] = 4

MAX_HAND_TILES: Final[int] = 14
MAX_MELDS_PER_PLAYER: Final[int] = 4
INITIAL_HAND_TILES: Final[int] = 13


def discard_bound(num_players: int, physical_tiles: int, dead_wall_tiles: int) -> int:
    """A river's safe capacity, including call chains and replacement draws.

    L = physical_tiles - 13 * num_players - dead_wall_tiles bounds live plus
    replacement draws: each kan (or future kita) trades a live draw for its
    replacement. Each discard follows a draw or chi/pon; at most four melds per
    player can be called. Thus D <= L + 4 * num_players. Two discards by the
    same player require another player's discard between them, giving ceil(D/2).
    """
    draws = physical_tiles - INITIAL_HAND_TILES * num_players - dead_wall_tiles
    calls = MAX_MELDS_PER_PLAYER * num_players
    return (draws + calls + 1) // 2


MAX_DORA_INDICATORS: Final[int] = 5
DEAD_WALL_TILES: Final[int] = 14
MAX_DISCARDS_PER_PLAYER: Final[int] = discard_bound(NUM_PLAYERS, NUM_PHYSICAL_TILES, DEAD_WALL_TILES)
HAS_CHI: Final[bool] = True
HAS_FOUR_WIND_DRAW: Final[bool] = True
HAS_FOUR_RIICHI_DRAW: Final[bool] = True
HAS_TRIPLE_RON_DRAW: Final[bool] = True
NOTEN_PENALTY_SCORE: Final[int] = 30
MIN_LIVE_DRAWS_FOR_RIICHI: Final[int] = 4
EAST_ROUND_LIMIT: Final[int] = NUM_PLAYERS - 1
HALF_ROUND_LIMIT: Final[int] = 2 * NUM_PLAYERS - 1

STARTING_POINTS: Final[int] = 25_000
TARGET_POINTS: Final[int] = 30_000
HONBA_BONUS: Final[int] = 300
RIICHI_BET: Final[int] = 1_000

RED_FIVE_TILE_TYPES: Final[tuple[int, int, int]] = (4, 13, 22)
RED_FIVE_TILE_IDS: Final[tuple[int, int, int]] = tuple(tile_type * 4 for tile_type in RED_FIVE_TILE_TYPES)

SENTINEL_TILE_ID: Final[int] = -1
SENTINEL_MELD_VALUE: Final[int] = -1
SENTINEL_DISCARD_VALUE: Final[int] = -1

NO_WINNER_NONE: Final[int] = 0
NO_WINNER_NORMAL: Final[int] = 1

# ``score`` is in units of 100 points, ``TARGET_POINTS`` in points.
TARGET_SCORE: Final[int] = TARGET_POINTS // 100
SUDDEN_DEATH_ROUNDS: Final[int] = NUM_PLAYERS
STARTING_SCORE: Final[int] = STARTING_POINTS // 100
RIICHI_BET_SCORE: Final[int] = RIICHI_BET // 100
HONBA_SCORE: Final[int] = HONBA_BONUS // 100
HONBA_PER_PAYER: Final[int] = HONBA_SCORE // (NUM_PLAYERS - 1)

LEGAL_ACTION_SIZE: Final[int] = Action.NUM_ACTION

FALSE = np.bool_(False)
TRUE = np.bool_(True)

TILE_RANGE = np.arange(NUM_TILE_TYPES, dtype = np.int32)
ZERO_MASK_1D = np.zeros(Action.NUM_ACTION, dtype = np.bool_)
ZERO_MASK_2D = np.zeros((NUM_PLAYERS, Action.NUM_ACTION), dtype = np.bool_)

# Deal from the end, draw downwards; the low indices hold the dead wall.
TILE_IDS = np.arange(NUM_PHYSICAL_TILES, dtype = np.int32)
FIRST_DRAW_IDX = NUM_PHYSICAL_TILES - 1 - INITIAL_HAND_TILES * NUM_PLAYERS
LIVE_WALL_TILES = FIRST_DRAW_IDX + 1 - DEAD_WALL_TILES
RINSHAN_IX: Final[int] = 10
FIRST_DORA_INDICATOR_IX: Final[int] = 9
# Physical ids retain the 136-id universe even when a table removes some ids.
TILE_COUNTS_WITH_RED = np.bincount(
    np.where((TILE_IDS % COPIES_PER_TILE == 0) & np.isin(TILE_IDS // COPIES_PER_TILE, np.array(RED_FIVE_TILE_TYPES)),
              34 + (TILE_IDS // COPIES_PER_TILE) // 9, TILE_IDS // COPIES_PER_TILE),
    minlength = NUM_TILE_TYPES_WITH_RED,
).astype(np.int32)
TILE_COUNTS = np.bincount(TILE_IDS // COPIES_PER_TILE, minlength = NUM_TILE_TYPES).astype(np.int32)
DORA_ARRAY = np.array(
    [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        0,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        9,
        19,
        20,
        21,
        22,
        23,
        24,
        25,
        26,
        18,
        28,
        29,
        30,
        27,
        32,
        33,
        31,
    ],
    dtype = np.int8,
)
