# NumPy execution port of the vendored Mahjax rule primitives.
# Copyright 2025 The Mahjax Authors. Licensed under Apache-2.0.
# See riichi_runtime/mahjax/NOTICE and LICENSE for attribution.
from __future__ import annotations

from typing import Tuple
import numpy as np
from .hand import Hand
from riichi_runtime.rules.tables import load_rule_cache
from .meld import EMPTY_MELD, Meld
from .tile import Tile
from .updates import set_at
Array = np.ndarray


def load_yaku_cache():
    return load_rule_cache('yaku')
WIND_TILE = np.array([27, 28, 29, 30], dtype = np.int8)
OUTSIDE_TILE = np.array([0, 8, 9, 17, 18, 26], dtype = np.int8)
TANYAO_TILE = np.array([1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15, 16, 19, 20, 21, 22, 23, 24, 25], dtype = np.int8)
KOKUSHI_TILE = np.array([0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33], dtype = np.int8)
ALL_GREEN_TILE = np.array([19, 20, 21, 23, 25, 32], dtype = np.int8)
SCORES = np.array([2000, 2000, 3000, 3000, 4000, 4000, 4000, 6000, 6000, 8000, 8000, 8000], dtype = np.int32)
NUM_TENHOU_YAKU = 52
powers_of_5_full = np.concatenate([5 ** np.arange(8, -1, -1)] * 3)


def _one_hot_at(x: Array, idx: Array) -> Array:
    return np.where((idx >= 0) & (idx < x.shape[0]), x[np.clip(idx, 0, x.shape[0] - 1)], 0)


def _dora_array_from_state(state: object) -> np.ndarray:
    indicators = np.stack((state.round_state.dora_indicators, state.round_state.ura_dora_indicators))
    dora_types = state.constants.DORA_ARRAY[Tile.to_tile_type(indicators)]
    return ((dora_types[..., None] == np.arange(Tile.NUM_TILE_TYPE)) & (indicators[..., None] != -1)).sum(axis = 1)


class _Internal:
    FullyConcealedHand = 0
    Riichi = 1
    Ippatsu = 2
    RobbingKan = 3
    DrawAfterKan = 4
    BottomOfTheSea = 5
    BottomOfTheRiver = 6
    Pinfu = 7
    AllSimples = 8
    PureDoubleChis = 9
    SeatWindEast = 10
    SeatWindSouth = 11
    SeatWindWest = 12
    SeatWindNorth = 13
    PrevalentWindEast = 14
    PrevalentWindSouth = 15
    PrevalentWindWest = 16
    PrevalentWindNorth = 17
    WhiteDragon = 18
    GreenDragon = 19
    RedDragon = 20
    DoubleRiichi = 21
    SevenPairs = 22
    OutsideHand = 23
    PureStraight = 24
    MixedTripleChis = 25
    TriplePons = 26
    ThreeKans = 27
    AllPons = 28
    ThreeConcealedPons = 29
    LittleThreeDragons = 30
    AllTerminalsAndHonors = 31
    TwicePureDoubleChis = 32
    TerminalsInAllSets = 33
    HalfFlush = 34
    FullFlush = 35
    Renhou = 36
    BlessingOfHeaven = 37
    BlessingOfEarth = 38
    BigThreeDragons = 39
    FourConcealedPons = 40
    CompletedFourConcealedPons = 41
    AllHonors = 42
    AllGreen = 43
    AllTerminals = 44
    NineGates = 45
    PureNineGates = 46
    ThirteenOrphans = 47
    CompletedThirteenOrphans = 48
    BigFourWinds = 49
    LittleFourWinds = 50
    FourKans = 51
    MAX_PATTERNS = 3
    _FAN_OPEN = np.zeros((NUM_TENHOU_YAKU,), dtype = np.int32)
    _FAN_OPEN = set_at(_FAN_OPEN, OutsideHand, 1)
    _FAN_OPEN = set_at(_FAN_OPEN, TerminalsInAllSets, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, PureStraight, 1)
    _FAN_OPEN = set_at(_FAN_OPEN, MixedTripleChis, 1)
    _FAN_OPEN = set_at(_FAN_OPEN, TriplePons, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, AllPons, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, ThreeConcealedPons, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, ThreeKans, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, SevenPairs, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, AllSimples, 1)
    _FAN_OPEN = set_at(_FAN_OPEN, HalfFlush, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, FullFlush, 5)
    _FAN_OPEN = set_at(_FAN_OPEN, AllTerminalsAndHonors, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, LittleThreeDragons, 2)
    _FAN_OPEN = set_at(_FAN_OPEN, WhiteDragon, 1)
    _FAN_OPEN = set_at(_FAN_OPEN, GreenDragon, 1)
    _FAN_OPEN = set_at(_FAN_OPEN, RedDragon, 1)
    _FAN_OPEN = set_at(
        set_at(set_at(set_at(_FAN_OPEN, SeatWindEast, 1), SeatWindSouth, 1), SeatWindWest, 1),
        SeatWindNorth,
        1
    )
    _FAN_OPEN = set_at(
        set_at(
            set_at(set_at(_FAN_OPEN, PrevalentWindEast, 1), PrevalentWindSouth, 1),
            PrevalentWindWest,
            1
        ),
        PrevalentWindNorth,
        1
    )
    _FAN_CLOSED = _FAN_OPEN.copy()
    _FAN_CLOSED = set_at(_FAN_CLOSED, FullyConcealedHand, 1)
    _FAN_CLOSED = set_at(_FAN_CLOSED, Riichi, 1)
    _FAN_CLOSED = set_at(_FAN_CLOSED, Pinfu, 1)
    _FAN_CLOSED = set_at(_FAN_CLOSED, PureDoubleChis, 1)
    _FAN_CLOSED = set_at(_FAN_CLOSED, TwicePureDoubleChis, 3)
    _FAN_CLOSED = set_at(_FAN_CLOSED, OutsideHand, 2)
    _FAN_CLOSED = set_at(_FAN_CLOSED, TerminalsInAllSets, 3)
    _FAN_CLOSED = set_at(_FAN_CLOSED, PureStraight, 2)
    _FAN_CLOSED = set_at(_FAN_CLOSED, MixedTripleChis, 2)
    _FAN_CLOSED = set_at(_FAN_CLOSED, HalfFlush, 3)
    _FAN_CLOSED = set_at(_FAN_CLOSED, FullFlush, 6)
    FAN = np.stack([_FAN_OPEN, _FAN_CLOSED], axis = 0)
    YAKUMAN = np.zeros((NUM_TENHOU_YAKU,), dtype = np.int32)
    YAKUMAN = set_at(YAKUMAN, BigThreeDragons, 1)
    YAKUMAN = set_at(YAKUMAN, FourConcealedPons, 1)
    YAKUMAN = set_at(YAKUMAN, CompletedFourConcealedPons, 1)
    YAKUMAN = set_at(YAKUMAN, AllHonors, 1)
    YAKUMAN = set_at(YAKUMAN, AllGreen, 1)
    YAKUMAN = set_at(YAKUMAN, AllTerminals, 1)
    YAKUMAN = set_at(YAKUMAN, NineGates, 1)
    YAKUMAN = set_at(YAKUMAN, PureNineGates, 1)
    YAKUMAN = set_at(YAKUMAN, ThirteenOrphans, 1)
    YAKUMAN = set_at(YAKUMAN, CompletedThirteenOrphans, 1)
    YAKUMAN = set_at(YAKUMAN, BigFourWinds, 1)
    YAKUMAN = set_at(YAKUMAN, LittleFourWinds, 1)
    YAKUMAN = set_at(YAKUMAN, FourKans, 1)
    YAKU_UPDATE_INDICES = np.array(
        [
            Pinfu,
            PureDoubleChis,
            TwicePureDoubleChis,
            OutsideHand,
            TerminalsInAllSets,
            PureStraight,
            MixedTripleChis,
            TriplePons,
            AllPons,
            ThreeConcealedPons,
            ThreeKans
        ],
        dtype = np.int32
    )
    YAKU_BEST_UPDATE_INDICES = np.array(
        [
            AllSimples,
            HalfFlush,
            FullFlush,
            AllTerminalsAndHonors,
            WhiteDragon,
            GreenDragon,
            RedDragon,
            LittleThreeDragons,
            FullyConcealedHand,
            Riichi
        ],
        dtype = np.int32
    )
    YAKUMAN_UPDATE_INDICES = np.array(
        [
            BigThreeDragons,
            BigFourWinds,
            LittleFourWinds,
            NineGates,
            ThirteenOrphans,
            AllTerminals,
            AllHonors,
            AllGreen,
            FourConcealedPons,
            FourKans
        ],
        dtype = np.int32
    )


class Yaku:
    CACHE = load_yaku_cache()
    MAX_PATTERNS = _Internal.MAX_PATTERNS

    @staticmethod
    def head(code: Array) -> Array:
        return Yaku.CACHE[code] & 15

    @staticmethod
    def chow(code: Array) -> Array:
        return Yaku.CACHE[code] >> 4 & 127

    @staticmethod
    def pung(code: Array) -> Array:
        return Yaku.CACHE[code] >> 11 & 511

    @staticmethod
    def n_pung(code: Array) -> Array:
        return Yaku.CACHE[code] >> 20 & 7

    @staticmethod
    def n_double_chow(code: Array) -> Array:
        return Yaku.CACHE[code] >> 23 & 3

    @staticmethod
    def outside(code: Array) -> Array:
        return Yaku.CACHE[code] >> 25 & 1

    @staticmethod
    def nine_gates(code: Array) -> Array:
        return Yaku.CACHE[code] >> 26

    @staticmethod
    def is_pure_straight(chow: Array) -> Array:
        return (chow & 73 == 73) | (chow >> 9 & 73 == 73) | (chow >> 18 & 73 == 73) == 1

    @staticmethod
    def is_triple_chow(chow: Array) -> Array:
        pat = 262657
        out = chow & pat == pat
        for s in range(1, 8):
            out = out | (chow >> s & pat == pat)
        return out

    @staticmethod
    def is_triple_pung(pung: Array) -> Array:
        pat = 262657
        out = pung & pat == pat
        for s in range(1, 9):
            out = out | (pung >> s & pat == pat)
        return out

    @staticmethod
    def update(
        is_pinfu: Array,
        has_outside: Array,
        n_double_chow: Array,
        all_chow: Array,
        all_pung: Array,
        n_concealed_pung: Array,
        nine_gates: Array,
        fu: Array,
        code: Array,
        suit: Array,
        last_tile_type: Array,
        is_ron: Array
    ) -> Tuple:
        chow = Yaku.chow(code)
        pung = Yaku.pung(code)
        open_end = (chow ^ chow & 1) << 2 | chow ^ chow & 64
        in_range = suit == last_tile_type // 9
        pos = last_tile_type % 9
        is_pinfu = is_pinfu & (((in_range == 0) | (open_end >> pos & 1 == 1)) & (pung == 0))
        has_outside = has_outside & (Yaku.outside(code) == 1)
        n_double_chow = n_double_chow + Yaku.n_double_chow(code)
        all_chow = all_chow | chow << 9 * suit
        all_pung = all_pung | pung << 9 * suit
        n_pung = Yaku.n_pung(code)
        chow_range = chow | chow << 1 | chow << 2
        loss = is_ron & in_range & (chow_range >> pos & 1 == 0) & (pung >> pos & 1 == 1)
        n_concealed_pung = n_concealed_pung + n_pung - loss
        nine_gates = nine_gates | (Yaku.nine_gates(code) == 1)
        outside_pung = pung & 257
        n_outside_pung = (outside_pung & 1) + (outside_pung >> 8 & 1)
        strong = in_range & (1 << Yaku.head(code) | (chow & 1) << 2 | chow & 64 | chow << 1) >> pos & 1
        outside_loss = loss & (outside_pung >> pos & 1)
        fu = fu + 4 * n_pung + 4 * n_outside_pung - 2 * loss - 2 * outside_loss + 2 * strong
        return (is_pinfu, has_outside, n_double_chow, all_chow, all_pung, n_concealed_pung, nine_gates, fu)

    @staticmethod
    def _chi_index(action: Array) -> Array:
        return np.where(
            (action == 78) | (action == 79),
            np.int32(0),
            np.where(
                (action == 80) | (action == 81),
                np.int32(1),
                np.where((action == 82) | (action == 83), np.int32(2), np.int32(-1))
            )
        )

    @staticmethod
    def _calc_addition(meld: Array) -> Array:
        target = Meld.target(meld)
        action = Meld.action(meld)
        types = np.arange(34)
        same = (3 * Meld.is_pon(meld).astype(np.int8) + 4 * Meld.is_kan(meld).astype(np.int8)) * (types == target).astype(np.int8)
        chi_idx = Yaku._chi_index(action)
        start = np.clip(target - chi_idx, 0, 31)
        run = ((types >= start) & (types < start + 3)).astype(np.int8) * Meld.is_chi(meld).astype(np.int8)
        return (same + run) * (meld != EMPTY_MELD).astype(np.int8)

    @staticmethod
    def flatten(hand: Array, melds: Array, n_meld: Array) -> Array:
        del n_meld
        addition = np.stack([Yaku._calc_addition(m) for m in melds]).sum(axis = 0)
        return Hand.to_34(hand) + addition

    @staticmethod
    def judge_hand_related(
        hand: Array,
        melds: Array,
        n_meld: Array,
        last_tile: Array,
        riichi: Array,
        is_ron: Array,
        prevalent_wind: Array,
        seat_wind: Array,
        dora: Array,
        use_red_fives: Array = np.bool_(True)
    ) -> Tuple[Array, Array, Array]:
        hand = Hand.add(hand, last_tile)
        red_fan = np.int32(0)
        if hand.shape[0] == Tile.NUM_TILE_TYPE_WITH_RED:
            red_fan = np.where(
                use_red_fives,
                np.sum(hand[Tile.NUM_TILE_TYPE:]).astype(np.int32) + np.sum(Meld.contains_red(melds)).astype(np.int32),
                np.int32(0)
            )
            hand = Hand.to_34(hand)
            last_tile_type = Tile.to_tile_type(last_tile)
        else:
            last_tile_type = last_tile
        dora = np.where(riichi, dora.sum(axis = 0), dora[0])
        seat_wind_tile_type = WIND_TILE[seat_wind]
        prevalent_wind_tile_type = WIND_TILE[prevalent_wind]
        is_hand_concealed = np.all(Meld.is_closed_kan(melds) | (melds == EMPTY_MELD))
        is_pinfu = np.full(
            Yaku.MAX_PATTERNS,
            is_hand_concealed & (n_meld == 0) & (last_tile_type < 27) & np.all(hand[27:31] < 3) & (hand[seat_wind_tile_type] == 0) & (hand[prevalent_wind_tile_type] == 0) & np.all(hand[31:34] == 0)
        )
        has_outside = np.full(Yaku.MAX_PATTERNS, np.all(Meld.has_outside(melds) | (melds == EMPTY_MELD)))
        meld_chow_bits = np.bitwise_or.reduce(Meld.chow(melds).astype(np.int32))
        meld_pung_bits = np.bitwise_or.reduce(Meld.suited_pung(melds).astype(np.int32))
        all_chow = np.full(Yaku.MAX_PATTERNS, meld_chow_bits, dtype = np.int32)
        all_pung = np.full(Yaku.MAX_PATTERNS, meld_pung_bits, dtype = np.int32)
        n_kan = np.sum(Meld.is_kan(melds) & (melds != EMPTY_MELD))
        n_closed_kan = np.sum(Meld.is_closed_kan(melds) & (melds != EMPTY_MELD))
        n_concealed_pung = np.sum(hand[27:] >= 3) - (is_ron & (last_tile_type >= 27) & (hand[last_tile_type] >= 3)) + n_closed_kan
        honor_tile_types = np.arange(27, 34, dtype = np.int32)
        ron_penalty = (is_ron & (honor_tile_types == last_tile_type)).astype(np.int32)
        seat_tt = seat_wind_tile_type
        prev_tt = prevalent_wind_tile_type
        seat_pair = hand[seat_tt] == 2
        prev_pair = hand[prev_tt] == 2
        renfu_pair = (seat_tt == prev_tt) & seat_pair
        wind_pair_fu = np.where(renfu_pair, np.int32(4), np.int32(0))
        wind_pair_fu = wind_pair_fu + np.where(~renfu_pair & seat_pair, np.int32(2), np.int32(0))
        wind_pair_fu = wind_pair_fu + np.where(~renfu_pair & prev_pair, np.int32(2), np.int32(0))
        fu = np.full(
            Yaku.MAX_PATTERNS,
            2 * (is_ron == 0) + np.sum(Meld.fu(melds)) + wind_pair_fu + np.any(hand[31:] == 2).astype(np.int32) * 2 + np.sum((hand[27:34] == 3).astype(np.int32) * 4 * (2 - ron_penalty)) + ((27 <= last_tile_type) & (hand[last_tile_type] == 2)).astype(np.int32),
            dtype = np.int32
        )
        codes = (hand[:27].astype(np.int32) * powers_of_5_full).reshape(3, 9).sum(axis = 1)
        ones = np.ones(Yaku.MAX_PATTERNS, dtype = np.bool_)
        zeros = np.zeros(Yaku.MAX_PATTERNS, dtype = np.int32)
        per_suit = [Yaku.update(ones,ones,zeros,zeros,zeros,zeros,~ones,zeros,
            code,np.int32(suit),last_tile_type,is_ron) for suit,code in enumerate(codes)]
        parts = tuple(np.stack([part[i] for part in per_suit]) for i in range(8))
        is_pinfu = is_pinfu & parts[0].all(axis = 0)
        has_outside = has_outside & parts[1].all(axis = 0)
        n_double_chow = parts[2].sum(axis = 0)
        all_chow = all_chow | np.bitwise_or.reduce(parts[3].astype(np.int32), axis = 0)
        all_pung = all_pung | np.bitwise_or.reduce(parts[4].astype(np.int32), axis = 0)
        n_concealed_pung = n_concealed_pung + parts[5].sum(axis = 0)
        nine_gates = parts[6].any(axis = 0)
        fu = fu + parts[7].sum(axis = 0)
        fu = fu * (is_pinfu == 0)
        fu = fu + 20 + 10 * (is_hand_concealed & is_ron)
        fu = fu + 10 * (~is_hand_concealed & (fu == 20))
        flatten = Yaku.flatten(hand, melds, n_meld)
        four_winds = np.sum(flatten[27:31] >= 3)
        three_dragons = np.sum(flatten[31:34] >= 3)
        has_tanyao = np.any(flatten[TANYAO_TILE])
        has_honor = np.any(flatten[27:] > 0)
        is_flush = np.any(flatten[0:9] > 0).astype(np.int32) + np.any(flatten[9:18] > 0).astype(np.int32) + np.any(flatten[18:27] > 0).astype(np.int32) == 1
        yaku_update_values = np.stack(
            [
                is_pinfu,
                is_hand_concealed & (n_double_chow == 1),
                n_double_chow == 2,
                has_outside & has_honor & has_tanyao,
                has_outside & (has_honor == 0),
                Yaku.is_pure_straight(all_chow),
                Yaku.is_triple_chow(all_chow),
                Yaku.is_triple_pung(all_pung),
                all_chow == 0,
                n_concealed_pung == 3,
                np.repeat(n_kan == 3, Yaku.MAX_PATTERNS)
            ]
        )
        yaku = np.zeros((NUM_TENHOU_YAKU, Yaku.MAX_PATTERNS), dtype = np.bool_)
        yaku = set_at(yaku, (_Internal.YAKU_UPDATE_INDICES, slice(None, None, None)), yaku_update_values)
        fan_row = _Internal.FAN[np.where(is_hand_concealed, 1, 0)]
        best_pattern = np.argmax(np.dot(fan_row, yaku) * 200 + fu)
        yaku_best = yaku[:, best_pattern]
        fu_best = fu[best_pattern]
        fu_best = fu_best + -fu_best % 10
        is_mentsu_hand = yaku_best[_Internal.TwicePureDoubleChis] | (np.sum(hand == 2) < 7)
        yaku_best = np.where(
            is_mentsu_hand,
            yaku_best,
            set_at(np.zeros(NUM_TENHOU_YAKU, dtype = np.bool_), _Internal.SevenPairs, True)
        )
        fu_best = np.where(is_mentsu_hand, fu_best, 25)
        has_outside_in_flatten = np.any(flatten[OUTSIDE_TILE] > 0)
        yaku_best_update = np.array(
            [
                ~(has_honor | has_outside_in_flatten),
                is_flush & has_honor,
                is_flush & (has_honor == 0),
                has_tanyao == 0,
                flatten[31] >= 3,
                flatten[32] >= 3,
                flatten[33] >= 3,
                np.all(flatten[31:34] >= 2) & (three_dragons >= 2),
                is_hand_concealed & (is_ron == 0),
                riichi
            ],
            dtype = np.bool_
        )
        yaku_best = set_at(yaku_best, _Internal.YAKU_BEST_UPDATE_INDICES, yaku_best_update)
        yaku_best = set_at(
            yaku_best,
            _Internal.PrevalentWindEast + prevalent_wind,
            flatten[prevalent_wind_tile_type] >= 3
        )
        yaku_best = set_at(yaku_best, _Internal.SeatWindEast + seat_wind, flatten[seat_wind_tile_type] >= 3)
        win_tile_count = hand[last_tile_type]
        four_concealed_tsumo = np.any((n_concealed_pung == 4) & (win_tile_count >= 3) & (is_ron == 0))
        four_concealed_single = np.any((n_concealed_pung == 4) & (win_tile_count == 2))
        yakuman_update_values = np.array(
            [
                three_dragons == 3,
                four_winds == 4,
                np.all(flatten[27:31] >= 2) & (four_winds == 3),
                np.any(nine_gates),
                np.all(hand[KOKUSHI_TILE] > 0) & (has_tanyao == 0),
                (has_tanyao == 0) & (has_honor == 0),
                np.all(flatten[0:27] == 0),
                np.sum(flatten[ALL_GREEN_TILE]) == np.sum(flatten),
                four_concealed_tsumo,
                n_kan == 4
            ],
            dtype = np.bool_
        )
        yakuman = np.zeros(NUM_TENHOU_YAKU, dtype = np.bool_)
        yakuman = set_at(yakuman, _Internal.YAKUMAN_UPDATE_INDICES, yakuman_update_values)
        yakuman = set_at(yakuman, _Internal.CompletedFourConcealedPons, four_concealed_single)
        yakuman = Yaku.name_completed_waits(yakuman, win_tile_count, last_tile_type)
        yakuman_num = np.dot(yakuman.astype(np.int32), _Internal.YAKUMAN)

        def _ret_yakuman() -> Tuple[Array, Array, Array]:
            return (yakuman, yakuman_num.astype(np.int32), np.int32(0))

        def _ret_normal() -> Tuple[Array, Array, Array]:
            fan_val = np.dot(_Internal.FAN[np.where(is_hand_concealed, 1, 0)], yaku_best.astype(np.int32)) + np.dot(flatten, dora) + red_fan
            return (yaku_best, fan_val.astype(np.int32), fu_best.astype(np.int32))
        return _ret_yakuman() if np.any(yakuman) else _ret_normal()

    @staticmethod
    def judge(hand: Array, is_ron: Array, player: Array, rs: object) -> Tuple[Array, Array, Array]:
        p = np.int32(player)
        melds = rs.players.melds[p]
        n_meld = rs.players.meld_counts[p]
        last_tile = np.where(is_ron, rs.round_state.target, rs.round_state.last_draw)
        riichi = rs.players.riichi[p]
        prevalent_wind = np.int32(rs.round_state.round // rs.constants.NUM_PLAYERS)
        seat_wind = np.int32(rs.round_state.seat_wind[p])
        dora = _dora_array_from_state(rs)
        return Yaku.judge_hand_related(
            hand = hand,
            melds = melds,
            n_meld = n_meld,
            last_tile = last_tile,
            riichi = riichi,
            is_ron = is_ron,
            prevalent_wind = prevalent_wind,
            seat_wind = seat_wind,
            dora = dora,
            use_red_fives = rs.round_state.use_red_fives
        )

    @staticmethod
    def name_completed_waits(yakuman: Array, win_tile_count: Array, last_tile_type: Array) -> Array:
        """Name a thirteen-sided kokushi and a pure nine gates as Tenhou names them: the kokushi whose winning
        tile makes its pair (``国士無双１３面``), and the nine gates whose tiles before the win were 1112345678999
        of the suit (``純正九蓮宝燈``), the winning tile then the one the shape held an extra of. Each stays one
        yakuman (``_Internal.YAKUMAN``); only its name changes."""
        kokushi, nine_gates = (yakuman[_Internal.ThirteenOrphans], yakuman[_Internal.NineGates])
        thirteen = kokushi & (win_tile_count == 2)
        number = last_tile_type % 9
        held = np.where((number == 0) | (number == 8), 3, 1)
        pure = nine_gates & (last_tile_type < 27) & (win_tile_count - 1 == held)
        yakuman = set_at(yakuman, _Internal.ThirteenOrphans, kokushi & ~thirteen)
        yakuman = set_at(yakuman, _Internal.CompletedThirteenOrphans, thirteen)
        yakuman = set_at(yakuman, _Internal.NineGates, nine_gates & ~pure)
        return set_at(yakuman, _Internal.PureNineGates, pure)
for _name in dir(_Internal):
    if _name.startswith('_'):
        continue
    _value = getattr(_Internal, _name)
    if isinstance(_value, (int, np.integer)):
        setattr(Yaku, _name, int(_value))
__all__ = ['NUM_TENHOU_YAKU', 'Yaku']
