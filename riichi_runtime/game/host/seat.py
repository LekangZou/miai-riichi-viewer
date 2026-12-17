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
"""Single-viewer Mahjong rules on host arrays.

Only the viewing hand is evaluated. Unknown hands and the wall remain -1;
public events supply transitions and settlement. The observation layout is fixed.
"""
from __future__ import annotations
from threading import RLock
from typing import NamedTuple
import numpy as np
from riichi_runtime.rules import action_contract as actions
from riichi_runtime.rules.errors import MahjongInputError
from riichi_runtime.mahjax.red_mahjong.action import Action
from . import legal as mj, records as rules, meld_counts
from .hand import Hand
from .meld import Meld
from .tile import Tile, River, EMPTY_RIVER, TILE_MASK
from .yaku import Yaku
from .constants import FIRST_DRAW_IDX
from .distance import private_observation_values
from .projection import PublicMeldCache, project_actor_observation
from .updates import set_at, add_at
SEATS, UNKNOWN = (4, -1)
_TILE_TYPES = np.concatenate((np.arange(34), [4, 13, 22]))
_EMPTY_RIVER, _RIVER_TILE = (int(EMPTY_RIVER), int(TILE_MASK))
_replace_registers = mj._replace_state
_init_meld = Meld.init
_meld_action = Meld.action
_add_meld = River.add_meld
_to_34 = Hand.to_34
_update_tracker = rules._update_tracker
_declare_riichi = mj._riichi
_called_discard_mask = mj._make_legal_action_mask_after_chi


def _replace_row(values, seat, row):
    return set_at(values, seat, np.asarray(row, dtype = values.dtype))


def _known_tile_counts(melds, kan_hand_red, use_red_fives, river, shown, hands, viewer):
    contributions = meld_counts._meld_counts37(melds, kan_hand_red, use_red_fives)[1].sum(axis = (0, 1), dtype = np.int32)
    return _visible_tile_counts(contributions, river, shown, hands, viewer)


def _visible_tile_counts(contributions, river, shown, hands, viewer):
    tiles = River.decode_tile(river)
    played = (tiles[..., None] == np.arange(37)).sum(axis = (0, 1), dtype = np.int32) + contributions
    visible = (np.arange(4) == viewer) | shown
    return played + np.where(visible[:, None], np.maximum(hands, 0), 0).sum(axis = 0, dtype = np.int32)


def observe_cached(lane, distances, waits, legal, meld_features):
    pl = lane.game.players
    return (
        project_actor_observation(lane, lane.viewer, lane.host_tracker, distances, waits, meld_features),
        np.empty(0, dtype = np.int32),
        actions.vocabulary_mask(lane, lane.viewer, legal),
        _visible_tile_counts(meld_features.physical_hand_counts, pl.river, lane.shown, pl.hand_with_red, lane.viewer)
    )


class MahjongSeatState(NamedTuple):
    """Observation registers owned by one viewer; no simulator key or chance step."""
    viewer: int | np.ndarray
    game: object
    phase: np.ndarray
    focus: np.ndarray
    claim_tile: np.ndarray
    turn_kind: np.ndarray
    passed: np.ndarray
    passed_tile: np.ndarray
    ended: np.ndarray
    shown: np.ndarray
    won_tile: np.ndarray
    tracker: rules.RiichiTracker
    reward: np.ndarray
    unknown_held: np.ndarray  # source-unknown private tiles; never an encoder input
    host_tracker: rules.SafetyTracker


def _with(values, index, value) -> np.ndarray:
    """A host copy of ``values`` with ``value`` written at ``index``."""
    out = np.array(values)
    out[index] = value
    return out


def _added(values, index, delta) -> np.ndarray:
    """A host copy of ``values`` with ``delta`` added at ``index``."""
    out = np.array(values)
    out[index] += delta
    return out


def _tile_type(tile: int) -> int:
    return int(_TILE_TYPES[tile])


def _commit(game, **updates) -> object:
    """``_replace_registers`` as host array writes, with the same native dtypes."""
    typed = {}
    for key, value in updates.items():
        owner = game.players if key in game.players.__dataclass_fields__ else game.round_state if key in game.round_state.__dataclass_fields__ else game
        typed[key] = np.asarray(value, dtype = getattr(owner, key).dtype)
    if 'current_player' in typed and 'legal_action_mask' not in typed:
        typed['legal_action_mask'] = np.asarray(game.players.legal_action_mask)
    return mj._replace_state(game, **typed)


def should_turn_indicator(game: object) -> bool:
    return int(game.round_state.n_kan_doras) < int(np.asarray(game.players.n_kan).sum())


def _commit_indicator(game: object) -> object:
    """``turn_indicator`` as a host commit."""
    return _commit(game, n_kan_doras = int(game.round_state.n_kan_doras) + 1)


def known_tile_counts(lane: MahjongSeatState, viewer: np.ndarray) -> np.ndarray:
    """Own tiles plus public rivers, meld contributions and revealed hands."""
    pl = lane.game.players
    return _known_tile_counts(
        pl.melds,
        lane.tracker.kan_hand_red,
        lane.game.round_state.use_red_fives,
        pl.river,
        lane.shown,
        pl.hand_with_red,
        viewer
    )


def _dealt_registers(
    counts: np.ndarray,
    dealer: np.ndarray,
    first_dealer: np.ndarray,
    round_: np.ndarray,
    round_limit: np.ndarray,
    honba: np.ndarray,
    kyotaku: np.ndarray,
    score: np.ndarray,
    dora: np.ndarray,
    viewer: np.ndarray
) -> tuple[mj.EnvState, rules.RiichiTracker]:
    """A dealt hand's registers: the viewer's tiles and waits; every other hand and the wall unknown."""
    game = mj._make_state(
        current_player = dealer,
        dealer = dealer,
        seat_wind = mj._calc_wind(dealer),
        init_wind = mj._calc_wind(first_dealer),
        round = round_,
        round_limit = round_limit,
        honba = honba,
        kyotaku = kyotaku,
        score = score,
        deck = np.full(136, UNKNOWN, dtype = np.int8),
        hand = set_at(np.full((4, 34), UNKNOWN, dtype = np.int8), viewer, Hand.to_34(counts)),
        hand_with_red = set_at(np.full((4, 37), UNKNOWN, dtype = np.int8), viewer, counts),
        hand_counts = np.full(4, 13, dtype = np.int8),
        dora_indicators = set_at(np.full(5, -1, dtype = np.int8), 0, dora)
    )
    game = game.replace(round_state = game.round_state.replace(score = np.asarray(score, dtype = np.float32)))
    return (_waits(game, viewer), rules.empty_tracker())


def _waits(game: object, seat: np.ndarray) -> object:
    waits = Hand.waits(game.players.hand[seat])
    discarded = River.decode_tile(game.players.river[seat])
    furiten = ((discarded >= 0) & waits[np.clip(Tile.to_tile_type(discarded), 0, 33)]).any()
    return _replace_registers(
        game,
        can_win = set_at(game.players.can_win, seat, waits),
        furiten_by_discard = set_at(game.players.furiten_by_discard, seat, furiten)
    )


def _draw_mask(game: object, seat: np.ndarray, tile: np.ndarray, replacement: np.ndarray) -> object:
    before = _replace_registers(game, last_draw = tile)
    yaku, _, _ = Yaku.judge(game.players.hand_with_red[seat], np.bool_(False), seat, before)
    hands = add_at(game.players.hand_with_red, (seat, tile), 1)
    judged = _replace_registers(game, has_yaku = set_at(game.players.has_yaku, (seat, 1), yaku.any()))
    evaluation = _replace_registers(
        judged,
        is_haitei = np.where(
            replacement,
            game.round_state.next_deck_ix < mj._live_wall_end_ix(game),
            game.round_state.is_haitei
        )
    )
    mask = mj._make_legal_action_mask_after_draw_w_riichi(evaluation, hands, seat, tile) if game.players.riichi[seat] else mj._make_legal_action_mask_after_draw(
        evaluation,
        hands,
        seat,
        tile,
        live_draws_left = game.round_state.next_deck_ix - mj._live_wall_end_ix(game) + replacement.astype(np.int32)
    )
    return _replace_registers(
        judged,
        hand_with_red = hands,
        hand = set_at(game.players.hand, seat, Hand.to_34(hands[seat])),
        legal_action_mask = set_at(game.players.legal_action_mask, seat, mask)
    )


def _claim_mask(
    game: object,
    seat: np.ndarray,
    actor: np.ndarray,
    tile: np.ndarray,
    kan: np.ndarray,
    closed: np.ndarray
) -> object:
    ron_state = _replace_registers(game, target = tile, current_player = actor)
    yaku, _, _ = Yaku.judge(game.players.hand_with_red[seat], np.bool_(True), seat, ron_state)
    judged = _replace_registers(ron_state, has_yaku = set_at(game.players.has_yaku, (seat, 0), yaku.any()))
    discard_mask = mj._make_legal_action_mask_after_discard(judged, game.players.hand_with_red[seat], seat, tile)
    kind = Tile.to_tile_type(tile)
    can_rob = game.players.can_win[seat, kind] & ~(game.players.furiten_by_discard[seat] | game.players.furiten_by_pass[seat])
    can_rob &= ~closed | mj._completes_thirteen_orphans(game.players.hand[seat], kind)
    mask = np.where(kan, set_at(np.zeros(Action.NUM_ACTION, dtype = np.bool_), Action.RON, can_rob), discard_mask)
    four_kans = ~kan & game.round_state.can_after_kan & (game.players.n_kan.sum() >= 4) & ((game.players.n_kan > 0).sum() >= 2)
    mask &= ~four_kans | (np.arange(Action.NUM_ACTION) == Action.RON)
    mask &= seat != actor
    mask = set_at(mask, Action.PASS, mask.any())
    # Same-turn furiten starts immediately only when the tile completes the hand without
    # an open RON offer; declining a legal RON sets furiten_by_pass on answer commitment.
    lets_go = ~kan & (seat != actor) & game.players.can_win[seat, kind] & ~mask[Action.RON]
    return _replace_registers(
        judged,
        legal_action_mask = set_at(game.players.legal_action_mask, seat, mask),
        furiten_by_pass = set_at(game.players.furiten_by_pass, seat, game.players.furiten_by_pass[seat] | lets_go)
    )


def _meld_hand_tiles(meld: np.ndarray) -> np.ndarray:
    """The tiles a called meld takes from its caller's hand, by tile index."""
    return meld_counts._meld_counts37(meld, np.bool_(False), np.bool_(True))[1]


def _discard_transition(
    lane: MahjongSeatState,
    actor: np.ndarray,
    tile: np.ndarray,
    tsumogiri: np.ndarray,
    own: np.ndarray
) -> MahjongSeatState:
    """Commit public registers and the known viewer's private hand in one dispatch."""
    game = lane.game
    viewer = np.asarray(lane.viewer, dtype = np.int32)
    game = _commit_indicator(game) if game.round_state.n_kan_doras < game.players.n_kan.sum() else game
    hand = add_at(game.players.hand_with_red[viewer], tile, -1)
    game = _replace_registers(
        game,
        hand_with_red = np.where(own, _replace_row(game.players.hand_with_red, viewer, hand), game.players.hand_with_red),
        hand = np.where(own, _replace_row(game.players.hand, viewer, Hand.to_34(hand)), game.players.hand)
    )
    pl = game.players
    river = River.add_discard(pl.river, tile, actor, pl.discard_counts[actor], tsumogiri, pl.riichi_declared[actor])
    game = _replace_registers(
        game,
        river = river,
        discard_counts = add_at(pl.discard_counts, actor, 1),
        hand_counts = add_at(pl.hand_counts, actor, -1),
        last_draw = -1,
        has_nagashi_mangan = set_at(pl.has_nagashi_mangan, actor, pl.has_nagashi_mangan[actor] & Tile.is_yaochu(tile)),
        ippatsu = set_at(pl.ippatsu, actor, False)
    )
    game = _waits(game, viewer) if own else game
    game = _claim_mask(game, viewer, actor, tile, np.bool_(False), np.bool_(False))
    game = _replace_registers(
        game,
        last_player = actor,
        target = tile,
        current_player = actor,
        can_after_kan = False,
        is_haitei = game.round_state.is_haitei | (game.round_state.next_deck_ix < mj._live_wall_end_ix(game))
    )
    tracker = rules._update_tracker(lane.tracker, lane.game, tile, actor, np.bool_(True))
    after = lane._replace(
        game = game,
        tracker = tracker,
        phase = np.int32(rules.CLAIM_AFTER_DISCARD),
        focus = actor,
        claim_tile = tile,
        turn_kind = np.int32(rules.TURN_NONE),
        passed = np.zeros(4, dtype = np.bool_),
        passed_tile = np.int32(-1)
    )
    return after._replace(host_tracker = rules.update_host_tracker(lane.host_tracker, lane, after, np.bool_(False)))


class SeatObservationCache:
    """Keep the viewer's current private geometry through other seats' events.

    Two slots retain the before-draw and after-draw cardinalities. Public
    discards, passes, scores, dora and riichi always enter the fresh projection.
    Cache keys include every distance input, and never any unknown hand.
    """

    def __init__(self):
        self._values = {}
        self._lock = RLock()

    def read(self, lane, seat):
        players, state = (lane.game.players, lane.game.round_state)
        hand = np.asarray(players.hand)[seat].astype(np.int32)
        melds = np.asarray(players.melds)[seat]
        count, wind, round_wind = (
            np.int32(value) for value in (
                np.asarray(players.meld_counts)[seat],
                np.asarray(state.seat_wind)[seat],
                int(state.round) // 4
            )
        )
        if ((hand < 0) | (hand > 4)).any():
            raise MahjongInputError('A seat observation requires known hand counts in 0..4.')
        key = (hand.tobytes(), melds.tobytes(), int(count), int(wind), int(round_wind))
        kind = int(hand.sum() % 3 == 2)
        with self._lock:
            previous = self._values.get(kind)
            if previous is not None and previous[0] == key:
                return previous[1]
            values = private_observation_values(hand, melds, int(count), int(wind), int(round_wind))[:2]
            self._values[kind] = (key, values)
            return values


class MahjongSeatRules:
    """Rules for exactly one viewer, with public action commits from a provider.

    There is deliberately no full-history or determinization method. A caller
    needing a concrete game must supply its actual world to the full rules, or
    obtain one from an explicitly chosen belief outside this interface.
    """

    def __init__(self, seat: int, *, version: str):
        if not 0 <= seat < SEATS:
            raise MahjongInputError('A seat is 0..3.')
        self.seat = seat
        self.version = version
        if version != actions.VERSION:
            raise MahjongInputError(f'Host Mahjong observations require host, got {version!r}.')
        self._observe = observe_cached
        self._observation_cache = SeatObservationCache()
        self._public_meld_cache = PublicMeldCache()

    def deal(
        self,
        hand: list[int],
        *,
        dealer: int,
        first_dealer: int,
        round_: int,
        honba: int,
        kyotaku: int,
        score: list[int],
        dora: int,
        reward: np.ndarray,
        east: bool
    ) -> MahjongSeatState:
        if len(hand) != 13:
            raise MahjongInputError('A dealt hand holds thirteen tiles.')
        counts = np.bincount(hand, minlength = 37).astype(np.int8)
        game, tracker = _dealt_registers(
            counts,
            np.int8(dealer),
            np.int8(first_dealer),
            np.int8(round_),
            np.int8(3 if east else 7),
            np.int32(honba),
            np.int8(kyotaku),
            np.asarray(score, dtype = np.float32),
            np.int8(dora),
            np.int32(self.seat)
        )
        return MahjongSeatState(
            viewer = self.seat,
            game = game,
            phase = np.int32(rules.TURN),
            focus = np.int32(dealer),
            claim_tile = np.int32(-1),
            turn_kind = np.int32(rules.TURN_DRAW),
            passed = np.zeros(4, dtype = bool),
            passed_tile = np.int32(-1),
            ended = np.int32(rules.END_NONE),
            shown = np.zeros(4, dtype = bool),
            won_tile = np.int32(-1),
            tracker = tracker,
            reward = np.broadcast_to(np.asarray(reward, dtype = np.int32), (4, 4)),
            unknown_held = np.int32(0), host_tracker = rules.empty_host_tracker()
        )

    def _check_viewer(self, lane: MahjongSeatState) -> None:
        if int(lane.viewer) != self.seat:
            raise MahjongInputError('The state belongs to a different private-information viewer.')

    def _legal(self, lane: MahjongSeatState) -> np.ndarray:
        """The viewer's native legal row."""
        return np.asarray(lane.game.players.legal_action_mask)[self.seat]

    def observe(self, lane: MahjongSeatState) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        return self.observe_with_inventory(lane)[:3]

    def observe_with_inventory(self, lane: MahjongSeatState) -> tuple[np.ndarray, ...]:
        """An observation plus physical known-tile counts from the same dispatch."""
        self._check_viewer(lane)
        if int(lane.unknown_held):
            raise MahjongInputError("Unknown private tiles cannot enter an observation.", reason = "missing_information")
        players = lane.game.players
        if (np.asarray(players.hand_with_red)[self.seat] < 0).any() or (np.asarray(players.hand_counts) < 0).any():
            raise MahjongInputError('A seat observation requires nonnegative known hand counts.')
        distances, waits = self._observation_cache.read(lane, self.seat)
        meld_features = self._public_meld_cache.read(players.melds, lane.tracker.kan_hand_red, lane.game.round_state.use_red_fives)
        result = self._observe(lane, distances, waits, self.native_action_mask(lane), meld_features)
        return tuple((np.asarray(value) for value in result))

    def native_action_mask(self, lane: MahjongSeatState) -> np.ndarray:
        """The served native mask, including forced DUMMY and idle NOOP."""
        mask = np.zeros(Action.NUM_ACTION + 1, dtype = bool)
        if int(lane.phase) == rules.HAND_END:
            mask[Action.DUMMY if int(lane.focus) == self.seat else Action.NUM_ACTION] = True
        elif int(lane.phase) == rules.TURN:
            if int(lane.focus) == self.seat:
                mask[:Action.NUM_ACTION] = self._legal(lane)
            else:
                mask[Action.NUM_ACTION] = True
        else:
            mask[:Action.NUM_ACTION] = self._legal(lane)
            if not mask.any():
                mask[Action.DUMMY if int(lane.focus) == self.seat else Action.NUM_ACTION] = True
        return mask

    def to_mahjax_action(self, lane: MahjongSeatState, action: int) -> int:
        """Translate a legal served action before committing semantic events."""
        self._check_viewer(lane)
        native = int(actions.vocabulary_to_mahjax(lane, self.seat, action))
        if not 0 <= native <= Action.NUM_ACTION:
            raise MahjongInputError(f'Invalid {self.version} action {action} for this state.')
        if not bool(self.native_action_mask(lane)[native]):
            raise MahjongInputError(f'The viewer cannot play action {action}.')
        return native

    def from_mahjax_action(self, lane: MahjongSeatState, action: int) -> int:
        """Name a native action in the vocabulary of this seat's model."""
        self._check_viewer(lane)
        if not 0 <= action <= Action.NUM_ACTION:
            raise MahjongInputError(f'Invalid Mahjax action {action}.')
        translated = int(actions.mahjax_to_vocabulary(lane, self.seat, action))
        if translated < 0:
            raise MahjongInputError(f'Mahjax action {action} has no tile in this state.')
        return translated

    def draw(self, lane: MahjongSeatState, actor: int, tile: int | None, *, replacement: bool = False) -> MahjongSeatState:
        """One observed draw; no program ever reads a wall position."""
        self._check_viewer(lane)
        if actor != self.seat and tile is not None:
            raise MahjongInputError("Only the viewer's draw may have a tile identity.")
        game = mj.accept_riichi(lane.game)
        next_deck_ix = int(game.round_state.next_deck_ix)
        if replacement:
            n_kan = np.asarray(game.players.n_kan)
            if should_turn_indicator(game):
                game = _commit_indicator(game)
            game = _commit(
                game,
                n_kan = _added(n_kan, actor, 1),
                can_after_kan = True,
                kan_declared = False,
                ippatsu = np.zeros(4, dtype = bool),
                last_deck_ix = 14 + int(n_kan.sum()) + 1
            )
            game = _waits(game, np.int32(self.seat))
        haitei = not replacement and next_deck_ix == int(game.round_state.last_deck_ix)
        game = _commit(game, current_player = actor, is_haitei = haitei)
        if actor == self.seat and tile is not None:
            game = _draw_mask(game, np.int32(self.seat), np.int32(tile), np.bool_(replacement))
        pl = game.players
        furiten = np.asarray(pl.furiten_by_pass)
        game = _commit(
            game,
            target = -1,
            last_draw = -1 if tile is None else tile,
            next_deck_ix = next_deck_ix - int(not replacement),
            hand_counts = _added(pl.hand_counts, actor, 1),
            furiten_by_pass = _with(furiten, actor, bool(furiten[actor]) and bool(np.asarray(pl.riichi)[actor]))
        )
        return lane._replace(
            game = game, unknown_held = np.int32(int(lane.unknown_held) + int(actor == self.seat and tile is None)),
            phase = np.int32(rules.TURN),
            focus = np.int32(actor),
            claim_tile = np.int32(-1),
            turn_kind = np.int32(rules.TURN_RINSHAN if replacement else rules.TURN_DRAW),
            host_tracker = lane.host_tracker._replace(passed = _with(lane.host_tracker.passed, actor, False))
        )

    def accept_riichi(self, lane: MahjongSeatState) -> MahjongSeatState:
        return lane._replace(game = mj.accept_riichi(lane.game))

    def declare_riichi(self, lane: MahjongSeatState, actor: int) -> MahjongSeatState:
        """Record a declaration; the legal mask describes our choices, never a log veto."""
        self._check_viewer(lane)
        game = _commit(lane.game, current_player = actor)
        if actor == self.seat:
            game = _declare_riichi(game)
        else:
            game = _commit(game, riichi_declared = _with(game.players.riichi_declared, actor, True))
        tracker = _update_tracker(lane.tracker, lane.game, np.int32(Action.RIICHI), np.int32(actor), np.bool_(True))
        return lane._replace(game = game, tracker = tracker, focus = np.int32(actor),
                             turn_kind = np.int32(rules.TURN_RIICHI),
                             passed = np.zeros(4, dtype = bool), passed_tile = np.int32(-1))


    def _consume_tiles(self, lane: MahjongSeatState, tiles: list[int]) -> tuple[np.ndarray, int]:
        """Consume named recorded tiles, disclosing an unknown only when the log names it."""
        row = np.array(lane.game.players.hand_with_red[self.seat])
        unknown = int(lane.unknown_held)
        for tile in tiles:
            if row[tile] > 0:
                row[tile] -= 1
            elif unknown > 0:
                unknown -= 1
            else:
                raise MahjongInputError("The viewer does not hold its consumed tile.", reason = "hand")
        return row, unknown

    def discard(self, lane: MahjongSeatState, actor: int, tile: int, tsumogiri: bool) -> MahjongSeatState:
        """Move the recorded tile, preserving its recorded discard flag."""
        self._check_viewer(lane)
        known = actor == self.seat and int(np.asarray(lane.game.players.hand_with_red)[actor, tile]) > 0
        if actor == self.seat:
            _, unknown = self._consume_tiles(lane, [tile])
            lane = lane._replace(unknown_held = np.int32(unknown))
        return _discard_transition(lane, np.int32(actor), np.int32(tile), np.bool_(tsumogiri), np.bool_(known))

    def close_claim(self, lane: MahjongSeatState, *, actor: int | None = None, action: int | None = None) -> MahjongSeatState:
        self._check_viewer(lane)
        row = self._legal(lane)
        priority = 3 if row[Action.RON] else 2 if row[[Action.PON, Action.PON_RED, Action.OPEN_KAN]].any() else 1
        executed = 0 if action is None else 3 if action == Action.RON else 2 if action in (Action.PON, Action.PON_RED, Action.OPEN_KAN) else 1
        passed = bool(row[Action.PASS]) and actor != self.seat and (executed <= priority)
        declined_ron = bool(row[Action.RON]) and (not (actor == self.seat and action == Action.RON))
        furiten = np.asarray(lane.game.players.furiten_by_pass)
        game = _commit(
            lane.game,
            furiten_by_pass = _with(furiten, self.seat, bool(furiten[self.seat]) or declined_ron)
        )
        recorded = np.array(lane.host_tracker.passed)
        recorded[self.seat, _tile_type(int(lane.claim_tile))] |= passed
        return lane._replace(
            game = game,
            passed = _with(np.zeros(4, dtype = bool), self.seat, passed),
            passed_tile = np.int32(int(lane.claim_tile) if passed else -1),
            host_tracker = lane.host_tracker._replace(passed = recorded)
        )

    def call(self, lane: MahjongSeatState, actor: int, action: int, consumed: list[int]) -> MahjongSeatState:
        """Commit the logged meld and actual consumed tiles, independently of our legal set."""
        self._check_viewer(lane)
        target, source = int(lane.claim_tile), int(lane.focus)
        expected = 3 if action == Action.OPEN_KAN else 2
        if len(consumed) != expected:
            raise MahjongInputError("A call consumes the wrong number of tiles.")
        lane = self.close_claim(lane, actor = actor, action = action)
        game = mj.accept_riichi(lane.game)
        pl = game.players
        idx = int(np.asarray(pl.meld_counts)[actor])
        if idx >= np.asarray(pl.melds).shape[1]:
            raise MahjongInputError("The recorded melds exceed the hand's capacity.", reason = "count")
        meld = _init_meld(np.int32(action), np.int32(target), np.int32((source - actor) % 4))
        hands, types = np.asarray(pl.hand_with_red), pl.hand
        if actor == self.seat:
            row, unknown = self._consume_tiles(lane, consumed)
            lane = lane._replace(unknown_held = np.int32(unknown))
            hands, types = _with(hands, actor, row), _with(types, actor, _to_34(row))
        pon = pl.pon
        if action in (Action.PON, Action.PON_RED):
            pon = _with(pon, (actor, _tile_type(target)), ((source - actor) % 4) << 2 | idx)
        river = _add_meld(pl.river, np.int32(action), np.int32(source),
                          np.asarray(pl.discard_counts)[source] - 1, np.int32((source - actor) % 4))
        furiten = np.asarray(pl.furiten_by_pass)
        game = _commit(game, current_player = actor, target = target, last_player = source,
                       hand = types, hand_with_red = hands,
                       melds = _with(pl.melds, (actor, idx), meld),
                       meld_counts = _added(pl.meld_counts, actor, 1),
                       hand_counts = _added(pl.hand_counts, actor, -expected),
                       pon = pon, river = river,
                       is_hand_concealed = _with(pl.is_hand_concealed, actor, False),
                       has_nagashi_mangan = _with(pl.has_nagashi_mangan, source, False),
                       furiten_by_pass = _with(furiten, actor, bool(furiten[actor]) and bool(np.asarray(pl.riichi)[actor])),
                       ippatsu = pl.ippatsu if action == Action.OPEN_KAN else np.zeros(4, dtype = bool),
                       draw_next = False, kan_declared = action == Action.OPEN_KAN)
        if actor == self.seat and action != Action.OPEN_KAN:
            rows = _called_discard_mask(game, game.players.hand_with_red, np.int32(actor), np.int32(target), np.int32(action))
            game = _commit(game, legal_action_mask = rows)
        return lane._replace(game = _commit(game, target = -1), phase = np.int32(rules.TURN),
                             focus = np.int32(actor), claim_tile = np.int32(-1), turn_kind = np.int32(rules.TURN_CALL))

    def kan(self, lane: MahjongSeatState, actor: int, consumed: list[int], *, added: bool) -> MahjongSeatState:
        self._check_viewer(lane)
        game = lane.game
        if not added and should_turn_indicator(game):
            game = _commit_indicator(game)
        pl = game.players
        kind = _tile_type(consumed[0])
        if len(consumed) != (1 if added else 4) or any((_tile_type(tile) != kind for tile in consumed)):
            raise MahjongInputError('A kan consumes the wrong tiles.')
        pon = int(np.asarray(pl.pon)[actor, kind])
        if added and not pon:
            raise MahjongInputError('A kan contradicts the public melds.', reason = 'call')
        hands, types = (np.asarray(pl.hand_with_red), pl.hand)
        if actor == self.seat:
            if any((int(hands[actor, tile]) < consumed.count(tile) for tile in consumed)):
                raise MahjongInputError('The viewer does not hold its kan tiles.')
        idx = pon & 3 if added else int(np.asarray(pl.meld_counts)[actor])
        tracker = lane.tracker
        if added:
            prior = np.asarray(pl.melds)[actor, idx]
            hand_red = any((tile >= 34 for tile in consumed)) or int(_meld_action(prior)) == Action.PON_RED
            tracker = tracker._replace(kan_hand_red = _with(tracker.kan_hand_red, (actor, idx), hand_red))
        meld = _init_meld(np.int32(37 + kind), np.int32(kind), np.int32(pon >> 2 if added else 0))
        if actor == self.seat:
            row, unknown = self._consume_tiles(lane, consumed)
            lane = lane._replace(unknown_held = np.int32(unknown))
            hands, types = _with(hands, actor, row), _with(types, actor, _to_34(row))
        game = _commit(
            game,
            melds = _with(pl.melds, (actor, idx), meld),
            meld_counts = _added(pl.meld_counts, actor, int(not added)),
            pon = _with(pl.pon, (actor, kind), 0),
            hand = types,
            hand_with_red = hands,
            hand_counts = _added(pl.hand_counts, actor, -len(consumed)),
            last_deck_ix = int(game.round_state.last_deck_ix) + int(not added),
            n_kan_doras = int(game.round_state.n_kan_doras) + int(not added),
            kan_declared = True
        )
        offered = consumed[0] if added else kind
        game = _claim_mask(
            game,
            np.int32(self.seat),
            np.int32(actor),
            np.int32(offered),
            np.bool_(True),
            np.bool_(not added)
        )
        game = _commit(game, current_player = actor, target = offered, last_player = actor)
        if bool(np.asarray(pl.riichi)[actor] | np.asarray(pl.riichi_declared)[actor]):
            tracker = tracker._replace(after_riichi = _with(tracker.after_riichi, (actor, kind), True))
        return lane._replace(
            game = game,
            tracker = tracker,
            phase = np.int32(rules.CLAIM_AFTER_KAN),
            focus = np.int32(actor),
            claim_tile = np.int32(offered),
            turn_kind = np.int32(rules.TURN_NONE),
            passed = np.zeros(4, dtype = bool),
            passed_tile = np.int32(-1)
        )

    def _build_hand_end(self, lane: MahjongSeatState, ended: int, shown: np.ndarray, won_tile: int = -1) -> MahjongSeatState:
        return lane._replace(
            phase = np.int32(rules.HAND_END),
            focus = np.asarray(lane.game.round_state.dealer).astype(np.int32),
            claim_tile = np.int32(-1),
            turn_kind = np.int32(rules.TURN_NONE),
            passed = lane.passed,
            passed_tile = lane.passed_tile,
            ended = np.int32(ended),
            shown = np.array(shown, dtype = bool),
            won_tile = np.int32(won_tile)
        )

    def finish_unknown(self, lane: MahjongSeatState) -> MahjongSeatState:
        """Retire a recorded hand whose terminal metadata is unavailable."""
        return self._build_hand_end(lane, rules.END_NONE, np.zeros(4, dtype = bool))

    def finish_win(self, lane: MahjongSeatState, winners: list[int], *, tsumo: bool) -> MahjongSeatState:
        """Finish the recorded win without asking whether we would allow it."""
        self._check_viewer(lane)
        if tsumo:
            lane = lane._replace(passed = np.zeros(4, dtype = bool), passed_tile = np.int32(-1))
        else:
            winner = self.seat if self.seat in winners else winners[0]
            lane = self.close_claim(lane, actor = winner, action = Action.RON)
        shown = np.zeros(4, dtype = bool)
        shown[winners] = True
        tile = int(lane.game.round_state.last_draw) if tsumo else int(lane.claim_tile)
        lane = lane._replace(game = _commit(lane.game, kyotaku = 0))
        return self._build_hand_end(lane, rules.END_TSUMO if tsumo else rules.END_RON, shown, tile)

    def finish_draw(self, lane: MahjongSeatState, *, reason: int | None) -> MahjongSeatState:
        """Finish a logged draw; public native eligibility does not replace its stated reason."""
        self._check_viewer(lane)
        if int(lane.phase) != rules.TURN and reason != rules.END_THREE_RONS:
            lane = self.close_claim(lane)
            lane = lane._replace(game = mj.accept_riichi(lane.game))
        else:
            lane = lane._replace(passed = np.zeros(4, dtype = bool), passed_tile = np.int32(-1))
        shown = np.zeros(4, dtype = bool)
        if reason == rules.END_KYUUSHU:
            shown[int(lane.focus)] = True
        elif reason in (rules.END_EXHAUSTIVE, rules.END_NAGASHI, rules.END_THREE_RONS):
            shown[self.seat] = bool(np.asarray(lane.game.players.can_win)[self.seat].any()) and (
                reason != rules.END_THREE_RONS or self.seat != int(lane.focus))
            if reason == rules.END_THREE_RONS:
                shown = np.arange(4) != int(lane.focus)
        elif reason == rules.END_FOUR_RIICHIS:
            shown[:] = True
        return self._build_hand_end(lane, rules.END_NONE if reason is None else reason, shown)
