# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
"""Immutable observed registers, with the native Mahjax field dtypes."""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from typing import ClassVar
from types import ModuleType
import numpy as np
from . import constants as table
from .meld import EMPTY_MELD
from .tile import EMPTY_RIVER
from .updates import set_at
FALSE, TRUE = np.bool_(False), np.bool_(True)


class Registers:
    def replace(self, **updates):
        return replace(self, **updates)

@dataclass(frozen = True)


class PlayerStateArrays(Registers):
    hand: np.ndarray = field(
        default_factory = lambda: np.zeros((table.NUM_PLAYERS, table.NUM_TILE_TYPES), dtype = np.int8)
    )
    hand_with_red: np.ndarray = field(
        default_factory = lambda: np.zeros((table.NUM_PLAYERS, table.NUM_TILE_TYPES_WITH_RED), dtype = np.int8)
    )
    hand_ids: np.ndarray = field(
        default_factory = lambda: np.full((table.NUM_PLAYERS, table.MAX_HAND_TILES), table.SENTINEL_TILE_ID, dtype = np.int16)
    )
    hand_counts: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.int8))
    drawn_tile: np.ndarray = field(
        default_factory = lambda: np.full((table.NUM_PLAYERS,), table.SENTINEL_TILE_ID, dtype = np.int16)
    )
    legal_action_mask: np.ndarray = field(
        default_factory = lambda: np.zeros((table.NUM_PLAYERS, table.LEGAL_ACTION_SIZE), dtype = np.bool_)
    )
    can_win: np.ndarray = field(
        default_factory = lambda: np.zeros((table.NUM_PLAYERS, table.NUM_TILE_TYPES), dtype = np.bool_)
    )
    has_yaku: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS, 2), dtype = np.bool_))
    fan: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS, 2), dtype = np.int32))
    fu: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS, 2), dtype = np.int32))
    yaku_bits: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS, 2, 52), dtype = np.bool_))
    melds: np.ndarray = field(
        default_factory = lambda: np.full((table.NUM_PLAYERS, table.MAX_MELDS_PER_PLAYER), EMPTY_MELD, dtype = np.uint16)
    )
    meld_tiles: np.ndarray = field(
        default_factory = lambda: np.full(
            (table.NUM_PLAYERS, table.MAX_MELDS_PER_PLAYER, 4),
            table.SENTINEL_TILE_ID,
            dtype = np.int16
        )
    )
    meld_info: np.ndarray = field(
        default_factory = lambda: np.full(
            (table.NUM_PLAYERS, table.MAX_MELDS_PER_PLAYER, 3),
            table.SENTINEL_MELD_VALUE,
            dtype = np.int8
        )
    )
    meld_counts: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.int8))
    river: np.ndarray = field(
        default_factory = lambda: np.full((table.NUM_PLAYERS, table.MAX_DISCARDS_PER_PLAYER), EMPTY_RIVER, dtype = np.uint16)
    )
    discards: np.ndarray = field(
        default_factory = lambda: np.full(
            (table.NUM_PLAYERS, table.MAX_DISCARDS_PER_PLAYER),
            table.SENTINEL_DISCARD_VALUE,
            dtype = np.int16
        )
    )
    discard_info: np.ndarray = field(
        default_factory = lambda: np.full(
            (table.NUM_PLAYERS, table.MAX_DISCARDS_PER_PLAYER, 4),
            table.SENTINEL_MELD_VALUE,
            dtype = np.int8
        )
    )
    discard_counts: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.int8))
    riichi: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    riichi_declared: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    riichi_step: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.int8))
    double_riichi: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    ippatsu: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    furiten_by_discard: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    furiten_by_pass: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    is_hand_concealed: np.ndarray = field(default_factory = lambda: np.ones((table.NUM_PLAYERS,), dtype = np.bool_))
    pon: np.ndarray = field(
        default_factory = lambda: np.zeros((table.NUM_PLAYERS, table.NUM_TILE_TYPES), dtype = np.int32)
    )
    has_won: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.bool_))
    n_kan: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.int8))
    has_nagashi_mangan: np.ndarray = field(default_factory = lambda: np.ones((table.NUM_PLAYERS,), dtype = np.bool_))

@dataclass(frozen = True)


class RoundState(Registers):
    constants: ClassVar[ModuleType] = table
    action_history: np.ndarray = field(default_factory = lambda: np.full((3, 200), -1, dtype = np.int8))
    round_step: np.int32 = field(default_factory = lambda: np.int32(0))
    history_overflow: np.bool_ = FALSE
    round: np.int8 = field(default_factory = lambda: np.int8(0))
    round_limit: np.int8 = field(default_factory = lambda: np.int8(table.HALF_ROUND_LIMIT))
    terminated_round: np.bool_ = FALSE
    honba: np.int32 = field(default_factory = lambda: np.int32(0))
    kyotaku: np.int8 = field(default_factory = lambda: np.int8(0))
    init_wind: np.ndarray = field(default_factory = lambda: np.arange(table.NUM_PLAYERS, dtype = np.int8))
    seat_wind: np.ndarray = field(default_factory = lambda: np.arange(table.NUM_PLAYERS, dtype = np.int8))
    dealer: np.int8 = field(default_factory = lambda: np.int8(0))
    order_points: np.ndarray = field(default_factory = lambda: np.zeros(table.NUM_PLAYERS, dtype = np.int32))
    score: np.ndarray = field(
        default_factory = lambda: np.full((table.NUM_PLAYERS,), table.STARTING_SCORE, dtype = np.float32)
    )
    deck: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PHYSICAL_TILES,), dtype = np.int8))
    next_deck_ix: np.int32 = field(default_factory = lambda: np.int32(table.FIRST_DRAW_IDX))
    last_deck_ix: np.int8 = field(default_factory = lambda: np.int8(table.DEAD_WALL_TILES))
    draw_next: np.bool_ = FALSE
    last_draw: np.int8 = field(default_factory = lambda: np.int8(-1))
    last_player: np.int8 = field(default_factory = lambda: np.int8(-1))
    dora_indicators: np.ndarray = field(default_factory = lambda: np.full((table.MAX_DORA_INDICATORS,), -1, dtype = np.int8))
    ura_dora_indicators: np.ndarray = field(default_factory = lambda: np.full((table.MAX_DORA_INDICATORS,), -1, dtype = np.int8))
    is_abortive_draw_normal: np.bool_ = FALSE
    dummy_count: np.int8 = field(default_factory = lambda: np.int8(0))
    is_haitei: np.bool_ = FALSE
    target: np.int8 = field(default_factory = lambda: np.int8(-1))
    n_kan_doras: np.int8 = field(default_factory = lambda: np.int8(0))
    kan_declared: np.bool_ = FALSE
    can_after_kan: np.bool_ = FALSE
    can_robbing_kan: np.bool_ = FALSE
    use_red_fives: np.bool_ = TRUE
    end_kind: np.int8 = field(default_factory = lambda: np.int8(-1))
    is_new_round: np.bool_ = FALSE

@dataclass(frozen = True)


class EnvState(Registers):
    constants: ClassVar[ModuleType] = table
    current_player: np.int8 = field(default_factory = lambda: np.int8(0))
    legal_action_mask: np.ndarray = field(default_factory = lambda: np.zeros((table.LEGAL_ACTION_SIZE,), dtype = np.bool_))
    players: PlayerStateArrays = field(default_factory = lambda: PlayerStateArrays())
    round_state: RoundState = field(default_factory = lambda: RoundState())
    step_count: np.int32 = field(default_factory = lambda: np.int32(0))
    rewards: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.float32))
    claim_answers: np.ndarray = field(default_factory = lambda: np.full((table.NUM_PLAYERS,), -1, dtype = np.int8))
    claim_priority: np.ndarray = field(default_factory = lambda: np.zeros((table.NUM_PLAYERS,), dtype = np.int8))
    terminated: np.bool_ = FALSE
    truncated: np.bool_ = FALSE

    @property
    def env_id(self) -> str:
        return table.ENV_ID


def _replace_state(state: EnvState, **updates) -> EnvState:
    env_updates = {}
    player_updates = {}
    round_updates = {}
    for key, value in updates.items():
        owner = state.players if key in state.players.__dataclass_fields__ else state.round_state if key in state.round_state.__dataclass_fields__ else state
        previous = getattr(owner, key)
        value = np.asarray(value, dtype = previous.dtype)
        if key == "legal_action_mask":
            ndim = getattr(value, "ndim", None)
            if ndim == 1:
                env_updates[key] = value
            else:
                player_updates[key] = value
        elif key in state.players.__dataclass_fields__:
            player_updates[key] = value
        elif key in state.round_state.__dataclass_fields__:
            round_updates[key] = value
        else:
            env_updates[key] = value

    players = state.players if not player_updates else state.players.replace(**player_updates)
    round_state = state.round_state if not round_updates else state.round_state.replace(**round_updates)
    current_player = env_updates.get("current_player", state.current_player)

    if "legal_action_mask" in env_updates and "legal_action_mask" not in player_updates:
        players = players.replace(
            legal_action_mask = set_at(players.legal_action_mask, current_player, env_updates['legal_action_mask'])
        )
    elif "legal_action_mask" not in env_updates and ("legal_action_mask" in player_updates or "current_player" in env_updates):
        env_updates["legal_action_mask"] = players.legal_action_mask[current_player]

    env_updates.setdefault("players", players)
    env_updates.setdefault("round_state", round_state)
    return state.replace(**env_updates)


def _make_state(*, state_cls = EnvState, **updates) -> EnvState:
    return _replace_state(state_cls(), **updates)


def _calc_wind(dealer):
    return ((np.arange(4,dtype = np.int8)-dealer)%4).astype(np.int8)
