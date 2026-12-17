# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
"""Known-seat legality and public call commits from the pinned Mahjax rules.

No function draws a wall or asks an unknown seat's legality.
"""
from __future__ import annotations
from typing import Optional
import numpy as np
from riichi_runtime.mahjax.red_mahjong.action import Action
from . import constants as four_player_table
from .hand import Hand
from .meld import Meld
from .tile import Tile, River
from .updates import set_at, add_at
from .state import EnvState, _make_state, _replace_state, _calc_wind
FALSE, TRUE = (np.bool_(False), np.bool_(True))
CHI_ACTIONS = np.arange(78, 84, dtype = np.int32)
TILE_TYPE_OF_37 = np.concatenate((np.arange(34), [4, 13, 22]))

def accept_riichi(game):
    pl, rs = (game.players, game.round_state)
    seat = int(rs.last_player)
    if pl.riichi[seat]:
        return game
    declared = pl.riichi_declared[seat]
    double = rs.next_deck_ix >= 79 and pl.meld_counts.sum() == 0
    return _replace_state(
        game,
        riichi = set_at(pl.riichi, seat, declared),
        riichi_declared = set_at(pl.riichi_declared, seat, False),
        score = add_at(rs.score, seat, -10 * declared),
        rewards = set_at(np.zeros(4, np.float32), seat, -10 * declared),
        kyotaku = np.int8(rs.kyotaku + declared),
        double_riichi = set_at(pl.double_riichi, seat, double if declared else pl.double_riichi[seat]),
        ippatsu = set_at(pl.ippatsu, seat, True if declared else pl.ippatsu[seat])
    )


def _live_wall_end_ix(state: EnvState) -> np.ndarray:
    """Haitei line: last drawable wall index; ``last_deck_ix`` advances per kan (王牌繰り)."""
    return state.round_state.last_deck_ix.astype(np.int32)


def _set_tile_type_action(mask: np.ndarray, tile_type: np.ndarray, value: np.ndarray) -> np.ndarray:
    tile_type = Tile.to_tile_type(tile_type)
    mask = set_at(mask, tile_type, value)
    return set_at(mask, Tile.to_red(tile_type), value) if Tile.is_tile_type_five(tile_type) else mask


def _is_first_turn(state: EnvState, next_deck_ix: np.ndarray) -> np.ndarray:
    return next_deck_ix >= state.constants.FIRST_DRAW_IDX - state.constants.NUM_PLAYERS


def _make_legal_action_mask_after_draw(
    state: EnvState,
    hand: np.ndarray,
    c_p: np.ndarray,
    new_tile: np.ndarray,
    *,
    live_draws_left: Optional[np.ndarray] = None
) -> np.ndarray:
    """
    Legal action mask for the player who drew a tile
    - Set discardable tiles
    - Set if the player can play CLOSED_KAN or ADDED_KAN
    - Set if the player can declare RIICHI
    - Set if the player can win by TSUMO

    ``live_draws_left`` is the number of live-wall draws still available
    AFTER the tile being decided on. Default None derives it for the normal
    ``_draw`` call site, which builds this mask with the PRE-decrement
    ``next_deck_ix`` (the drawn tile is already in hand), so the count is
    ``next_deck_ix - live_wall_end``. The rinshan call site draws from the
    dead wall with ``last_deck_ix`` already advanced, so it passes its own
    count explicitly.
    """
    new_tile_type = Tile.to_tile_type(new_tile)
    tiles_ok = (hand[c_p] > 0).astype(np.bool_)
    tiles_ok = set_at(tiles_ok, new_tile, hand[c_p, new_tile] >= 2)
    mask = set_at(state.constants.ZERO_MASK_1D, slice(None, Tile.NUM_TILE_TYPE_WITH_RED, None), tiles_ok)
    mask = set_at(mask, Action.TSUMOGIRI, TRUE)
    cannot_kan = state.players.n_kan.sum() >= 4
    tile_types = np.arange(Tile.NUM_TILE_TYPE, dtype = np.int32)
    own = hand[c_p]
    five = Tile.is_tile_type_five(tile_types)
    closed = np.where(five, (own[:34] == 3) & (own[Tile.to_red(tile_types)] == 1), own[:34] == 4)
    added = (Hand.to_34(own) == 1) & (state.players.pon[c_p] > 0)
    can_kan = (closed | added) & ~state.round_state.is_haitei & ~cannot_kan
    mask = set_at(mask, slice(Tile.NUM_TILE_TYPE_WITH_RED, Action.TSUMOGIRI, None), can_kan)
    if live_draws_left is None:
        live_draws_left = state.round_state.next_deck_ix - _live_wall_end_ix(state)
    no_next_draw = live_draws_left < state.constants.MIN_LIVE_DRAWS_FOR_RIICHI
    cannot_afford_stick = state.round_state.score[c_p] < state.constants.RIICHI_BET_SCORE
    can_riichi = np.where(
        state.players.riichi[c_p] | ~state.players.is_hand_concealed[c_p] | no_next_draw | cannot_afford_stick,
        FALSE,
        Hand.can_riichi(hand[c_p])
    )
    mask = set_at(mask, Action.RIICHI, can_riichi)
    can_tsumo = state.players.can_win[c_p, new_tile_type]
    _can_after_kan = state.round_state.can_after_kan
    _is_haitei = state.round_state.is_haitei
    _has_yaku = state.players.has_yaku[c_p, 1]
    mask = set_at(
        mask,
        Action.TSUMO,
        can_tsumo & (state.players.is_hand_concealed[c_p] | _can_after_kan | _is_haitei | _has_yaku)
    )
    can_kyuushu = Hand.can_kyuushu(hand[c_p]) & _is_first_turn(state, state.round_state.next_deck_ix - 1) & (state.players.meld_counts.sum() == 0)
    mask = set_at(mask, Action.KYUUSHU, can_kyuushu)
    return mask


def _make_legal_action_mask_after_draw_w_riichi(state: EnvState, hand: np.ndarray, c_p: np.ndarray, new_tile: np.ndarray) -> np.ndarray:
    """
    Legal action mask for the player who drew a tile and declared RIICHI
    - Set if the player can play CLOSED_KAN
    - Set if the player can win by TSUMO
    """
    new_tile_type = Tile.to_tile_type(new_tile)
    mask = set_at(state.constants.ZERO_MASK_1D, Action.TSUMOGIRI, TRUE)
    can_closed_kan = Hand.can_closed_kan_after_riichi(hand[c_p], new_tile_type, state.players.can_win[c_p]) & ~state.round_state.is_haitei & ~(state.players.n_kan.sum() >= 4)
    mask = set_at(mask, Tile.NUM_TILE_TYPE_WITH_RED + new_tile_type, can_closed_kan)
    mask = set_at(mask, Action.TSUMO, state.players.can_win[c_p, new_tile_type])
    return mask


def _make_legal_action_mask_after_discard(state: EnvState, hand: np.ndarray, c_p: np.ndarray, tile: np.ndarray) -> np.ndarray:
    """
    Legal action mask for the player who discarded a tile
    - For melds (CHI, PON, OPEN_KAN)
    - For RON
    """
    haitei = state.round_state.is_haitei | (state.round_state.next_deck_ix < _live_wall_end_ix(state))
    riichi = state.players.riichi[c_p]
    discarder = state.current_player
    src = (discarder - c_p) % state.constants.NUM_PLAYERS
    cannot_meld = riichi | haitei
    cannot_kan = state.players.n_kan.sum() >= 4
    chi_mask = state.constants.ZERO_MASK_1D
    if state.constants.HAS_CHI:
        chi_mask = _mask_for_chi(hand, tile, state.constants) & ~cannot_meld & (src == state.constants.NUM_PLAYERS - 1)
    pm_mask = _mask_for_pon_open_kan(hand, tile, cannot_kan, state.constants) & ~cannot_meld
    can_ron = state.players.can_win[c_p, Tile.to_tile_type(tile)]
    has_yaku = state.players.has_yaku[c_p, 0]
    is_furiten = state.players.furiten_by_discard[c_p] | state.players.furiten_by_pass[c_p]
    ron_ok = (has_yaku | haitei) & can_ron & ~is_furiten
    mask = chi_mask | pm_mask
    mask = set_at(mask, Action.RON, ron_ok)
    return mask


def _discard_tile_mask_after_chi(hand_after_chi: np.ndarray, target: np.ndarray, action: np.ndarray) -> np.ndarray:
    """
    Tile-type discard mask after CHI with kuikae (swap-calling) prohibited.
    - ``hand_after_chi`` is the caller's hand (with red) after the CHI meld is removed.
    - Prohibit the swap-calling tile type (if any) and the called tile type.
    """
    prohibitive_tile_type = Meld.prohibitive_tile_type_after_chi(action, target)
    tile_mask = hand_after_chi > 0
    tile_mask = _set_tile_type_action(tile_mask, prohibitive_tile_type, FALSE) if prohibitive_tile_type >= 0 else tile_mask
    tile_mask = _set_tile_type_action(tile_mask, Tile.to_tile_type(target), FALSE)
    return tile_mask


def _mask_for_chi(hand: np.ndarray, tile: np.ndarray, table = four_player_table) -> np.ndarray:
    """All six chi choices from their two consumed tiles and kuikae masks."""
    tile_type = Tile.to_tile_type(tile)
    neighbors = tile_type + np.asarray(((1, 2), (-1, 1), (-2, -1)), np.int32)
    rank = tile_type % 9
    in_suit = (tile_type < 27) & np.asarray((rank < 7, (rank > 0) & (rank < 8), rank > 1))
    black = (hand[np.clip(neighbors, 0, len(hand) - 1)] > 0).all(axis = -1)
    types = Hand.to_34(hand)
    combined = (types[np.clip(neighbors, 0, len(types) - 1)] > 0).all(axis = -1)
    red = Hand.has_red_of(hand, neighbors)
    can_chi = np.stack((black, combined & red.any(axis = -1)), axis = -1) & in_suit[:, None]
    red_choice = np.asarray((False, True))[None, :, None]
    consumed = np.where(red_choice & red[:, None, :], Tile.to_red(neighbors)[:, None, :], neighbors[:, None, :])
    if hand.shape[0] == Tile.NUM_TILE_TYPE:
        consumed = Tile.to_tile_type(consumed)
    keys = np.arange(hand.shape[0])
    removal = (consumed[..., None] == keys).sum(axis = -2).astype(hand.dtype)
    remaining = hand[None, None, :] - removal
    forbidden = np.asarray((np.where(rank != 6, tile_type + 3, -1), -1, np.where(rank != 2, tile_type - 3, -1)))
    key_types = Tile.to_tile_type(keys)
    blocked = (key_types[None, :] == tile_type) | (forbidden[:, None] >= 0) & (key_types[None, :] == forbidden[:, None])
    has_discard = ((remaining > 0) & ~blocked[:, None, :]).any(axis = -1)
    return set_at(table.ZERO_MASK_1D, CHI_ACTIONS, (can_chi & has_discard).reshape(6))


def _mask_for_pon_open_kan(hand: np.ndarray, tile: np.ndarray, cannot_kan: np.ndarray, table = four_player_table) -> np.ndarray:
    """
    - Check if the player can play PON or OPEN_KAN with the target tile
    """
    legal_action_mask = table.ZERO_MASK_1D
    legal_action_mask = set_at(legal_action_mask, Action.PON, Hand.can_no_red_pon(hand, tile))
    legal_action_mask = set_at(legal_action_mask, Action.PON_RED, Hand.can_red_pon(hand, tile))
    legal_action_mask = set_at(legal_action_mask, Action.OPEN_KAN, Hand.can_open_kan(hand, tile) & ~cannot_kan)
    return legal_action_mask


def _append_meld(state: EnvState, meld: np.ndarray, player: np.ndarray) -> EnvState:
    """
    Append the meld to the state
    """
    melds = set_at(state.players.melds, (player, state.players.meld_counts[player]), meld)
    n_meld = add_at(state.players.meld_counts, player, 1)
    return _replace_state(state, melds = melds, meld_counts = n_meld)


def _completes_thirteen_orphans(hand: np.ndarray, tile_type: np.ndarray) -> np.ndarray:
    """Whether ``tile_type`` completes the 34-count ``hand`` as 国士無双: every
    terminal and honour at least once, fourteen tiles, all of them terminals or
    honours (so a hand with melds, being shorter, never qualifies)."""
    completed = add_at(hand.astype(np.int32), tile_type, 1)
    yaochu = Tile.is_yaochu(np.arange(Tile.NUM_TILE_TYPE))
    return np.all(np.where(yaochu, completed >= 1, completed == 0)) & (completed.sum() == 14)


def _clear_furiten_by_pass(state: EnvState, c_p: np.ndarray) -> EnvState:
    """Furiten by pass lasts only until the player's own turn comes round again.

    ``_draw`` does this for a normal turn; a turn taken by pon / chi / open kan
    has no draw, so those call it directly. Riichi keeps the player furiten.
    """
    return _replace_state(
        state,
        furiten_by_pass = set_at(
            state.players.furiten_by_pass,
            c_p,
            state.players.furiten_by_pass[c_p] & state.players.riichi[c_p]
        )
    )


def _open_kan(state: EnvState):
    """
    Apply OPEN_KAN
    - Generate a meld from the target
    - Update the hand and meld
    """
    c_p = state.current_player
    l_p = state.round_state.last_player
    state = accept_riichi(state)
    state = _clear_furiten_by_pass(state, c_p)
    src = (l_p - c_p) % state.constants.NUM_PLAYERS
    meld = Meld.init(Action.OPEN_KAN, state.round_state.target, src)
    state = _append_meld(state, meld, c_p)
    hand_with_red = set_at(
        state.players.hand_with_red,
        c_p,
        Hand.open_kan(state.players.hand_with_red[c_p], state.round_state.target)
    )
    hand = set_at(state.players.hand, c_p, Hand.to_34(hand_with_red[c_p]))
    is_hand_concealed = set_at(state.players.is_hand_concealed, c_p, FALSE)
    river = River.add_meld(state.players.river, Action.OPEN_KAN, l_p, state.players.discard_counts[l_p] - 1, src)
    return _replace_state(
        state,
        hand = hand,
        hand_with_red = hand_with_red,
        target = np.int8(-1),
        is_hand_concealed = is_hand_concealed,
        river = river,
        has_nagashi_mangan = set_at(state.players.has_nagashi_mangan, l_p, FALSE)
    )


def _pon(state: EnvState, action: np.ndarray):
    """
    Apply PON
    - Generate a meld from the target
    - Update the hand and meld
    """
    c_p = state.current_player
    l_p = state.round_state.last_player
    tar = state.round_state.target
    state = accept_riichi(state)
    state = _clear_furiten_by_pass(state, c_p)
    src = (l_p - c_p) % state.constants.NUM_PLAYERS
    meld = Meld.init(action, tar, src)
    state = _append_meld(state, meld, c_p)
    pon_hand = Hand.pon(state.players.hand_with_red[c_p], tar, action)
    hand_with_red = set_at(state.players.hand_with_red, c_p, pon_hand)
    hand = set_at(state.players.hand, c_p, Hand.to_34(pon_hand))
    is_hand_concealed = set_at(state.players.is_hand_concealed, c_p, FALSE)
    tar_type = Tile.to_tile_type(tar)
    pon = set_at(state.players.pon, (c_p, tar_type), np.int8(src << 2 | state.players.meld_counts[c_p] - 1))
    river = River.add_meld(state.players.river, action, l_p, state.players.discard_counts[l_p] - 1, src)
    player_masks = set_at(
        set_at(
            state.constants.ZERO_MASK_2D,
            (c_p, slice(None, Tile.NUM_TILE_TYPE_WITH_RED, None)),
            _set_tile_type_action((hand_with_red[c_p] > 0).astype(np.bool_), tar, FALSE)
        ),
        (c_p, Action.PASS),
        FALSE
    )
    return _replace_state(
        state,
        target = np.int8(-1),
        is_hand_concealed = is_hand_concealed,
        pon = pon,
        hand = hand,
        hand_with_red = hand_with_red,
        legal_action_mask = player_masks,
        river = river,
        has_nagashi_mangan = set_at(state.players.has_nagashi_mangan, l_p, FALSE),
        ippatsu = np.zeros(state.constants.NUM_PLAYERS, dtype = np.bool_),
        draw_next = FALSE
    )


def _chi(state: EnvState, action: np.ndarray):
    """
    Apply CHI
    - Generate a meld from the target
    - Update the hand and meld
    """
    c_p = state.current_player
    tar_p = state.round_state.last_player
    tar = state.round_state.target
    state = accept_riichi(state)
    state = _clear_furiten_by_pass(state, c_p)
    meld = Meld.init(action, tar, src = np.int32(state.constants.NUM_PLAYERS - 1))
    state = _append_meld(state, meld, c_p)
    chi_hand = Hand.chi(state.players.hand_with_red[c_p], tar, action)
    hand_with_red = set_at(state.players.hand_with_red, c_p, chi_hand)
    hand = set_at(state.players.hand, c_p, Hand.to_34(chi_hand))
    is_hand_concealed = set_at(state.players.is_hand_concealed, c_p, FALSE)
    player_masks = set_at(
        _make_legal_action_mask_after_chi(state, hand_with_red, c_p, tar, action),
        (c_p, Action.PASS),
        FALSE
    )
    river = River.add_meld(
        state.players.river,
        action,
        tar_p,
        state.players.discard_counts[tar_p] - 1,
        np.int32(state.constants.NUM_PLAYERS - 1)
    )
    return _replace_state(
        state,
        target = np.int8(-1),
        is_hand_concealed = is_hand_concealed,
        hand = hand,
        hand_with_red = hand_with_red,
        legal_action_mask = player_masks,
        river = river,
        has_nagashi_mangan = set_at(state.players.has_nagashi_mangan, tar_p, FALSE),
        ippatsu = np.zeros(state.constants.NUM_PLAYERS, dtype = np.bool_),
        draw_next = FALSE
    )


def _make_legal_action_mask_after_chi(
    state: EnvState,
    hand: np.ndarray,
    c_p: np.ndarray,
    target: np.ndarray,
    action: np.ndarray
) -> np.ndarray:
    """
    Generate legal action after CHI
    - Prohibit eating changes (喰いかえ)
    - If the prohibited tile is 5, also prohibit red tiles
    """
    tile_mask = _discard_tile_mask_after_chi(hand[c_p], target, action)
    player_mask = set_at(state.constants.ZERO_MASK_1D, slice(None, Tile.NUM_TILE_TYPE_WITH_RED, None), tile_mask)
    player_masks = set_at(state.constants.ZERO_MASK_2D, c_p, player_mask)
    return player_masks


def _riichi(state: EnvState):
    """
    Apply RIICHI
    - Set the RIICHI declared flag
    - Generate the legal action for the player after RIICHI
    """
    c_p = state.current_player
    discard_candidates = Hand.tenpai_after_discard(state.players.hand_with_red[c_p])[TILE_TYPE_OF_37]
    legal_action_mask_for_discard = discard_candidates & (state.players.hand_with_red[c_p] > 0)
    player_mask = set_at(
        state.constants.ZERO_MASK_1D,
        slice(None, Tile.NUM_TILE_TYPE_WITH_RED, None),
        legal_action_mask_for_discard
    )
    player_mask = set_at(
        player_mask,
        state.round_state.last_draw,
        (state.players.hand_with_red[c_p, state.round_state.last_draw] >= 2) & legal_action_mask_for_discard[state.round_state.last_draw]
    )
    player_mask = set_at(player_mask, Action.TSUMOGIRI, legal_action_mask_for_discard[state.round_state.last_draw])
    return _replace_state(
        state,
        legal_action_mask = set_at(state.players.legal_action_mask, c_p, player_mask),
        riichi_declared = set_at(state.players.riichi_declared, c_p, TRUE),
        draw_next = FALSE
    )
