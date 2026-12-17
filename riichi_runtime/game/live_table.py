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
"""The authoritative RiichiEnv table and its seats' private MJAI streams.

The unchanged wheel supplies legality, events, settlement and match progression.
Every hand is dealt from a complete wall the caller gives, so a table played
again from its walls and moves is the same table whatever generator the wheel
carries. The wheel deals its own next hand in the step that ends a hand; the
table keeps that hand's place in the match (dealer, round, counters and scores),
sets its deal aside and waits for ``deal``. A completed hand is replayed in the
same wheel's single-hand mode to retain its result objects; its emitted hand
and payments must equal the authoritative run exactly.
"""

from __future__ import annotations

from collections import Counter
import copy
from dataclasses import dataclass
from typing import Sequence

from riichienv import Action as NativeAction, ActionType, GameRule, RiichiEnv, WinResult

from riichi_runtime.mahjax.red_mahjong.action import Action
from .host.yaku import _Internal
from riichi_runtime.seeding import RngFactory
from .mjai_events import private
from .mjai_tiles import TILE_NAMES, tile_id, tile_type
from .riichienv_adapter import (ActionChoice, SeatRotation, action_choices, game_mode, indicator_slots,
                                physical_wall, table_rules, tile_kind, wall_rules)
from .table_rules import TableRules


_REASONS = {
    "exhaustive_draw": "exhaustive", "nagashimangan": "nagashi", "kyushu_kyuhai": "kyuushu",
    "sufuurenta": "four_winds", "suucha_riichi": "four_riichis", "suukansanra": "four_kans",
    "sanchaho": "three_rons",
}
TENHOU_YAKU = (
    "門前清自摸和", "立直", "一発", "槍槓", "嶺上開花", "海底摸月", "河底撈魚", "平和", "断幺九", "一盃口",
    "自風 東", "自風 南", "自風 西", "自風 北", "場風 東", "場風 南", "場風 西", "場風 北",
    "役牌 白", "役牌 發", "役牌 中", "両立直", "七対子", "混全帯幺九", "一気通貫", "三色同順", "三色同刻",
    "三槓子", "対々和", "三暗刻", "小三元", "混老頭", "二盃口", "純全帯幺九", "混一色", "清一色", "人和",
    "天和", "地和", "大三元", "四暗刻", "四暗刻単騎", "字一色", "緑一色", "清老頭", "九蓮宝燈", "純正九蓮宝燈",
    "国士無双", "国士無双１３面", "大四喜", "小四喜", "四槓子", "ドラ", "裏ドラ", "赤ドラ",
)
_LIMITS = {2000: "満貫", 3000: "跳満", 4000: "倍満", 6000: "三倍満", 8000: "数え役満"}
# RiichiEnv yaku.id values, distinct from the renderer's Tenhou indices.
_NATIVE_SEAT_WIND_YAKU = 10
_NATIVE_ROUND_WIND_YAKU = 11
_NATIVE_KITA_DORA = 34
# These context yaku are not stored in the host's static FAN array.
_TENHOU_ONE_HAN_CONTEXT = frozenset(TENHOU_YAKU.index(name) for name in
                                  ("一発", "槍槓", "嶺上開花", "海底摸月", "河底撈魚"))
_TENHOU_DOUBLE_RIICHI = TENHOU_YAKU.index("両立直")
_TENHOU_DORA = TENHOU_YAKU.index("ドラ")
_TENHOU_URA = TENHOU_YAKU.index("裏ドラ")
_TENHOU_RED = TENHOU_YAKU.index("赤ドラ")
_DEAD_WALL_TILES = 14


def _environment(rules: TableRules, length: str, seed: int) -> RiichiEnv:
    return RiichiEnv(game_mode = game_mode(rules, length), rule = GameRule.default_tenhou(), seed = seed)


def _hand_names(hand: list[int]) -> list[str]:
    return [TILE_NAMES[kind] for kind in sorted(tile_kind(tile) for tile in hand)]


@dataclass
class _Hand:
    wall: list[int]
    start: dict
    events: list[dict]
    actions: list[dict[int, NativeAction]]

    def copied(self) -> _Hand:
        return _Hand(list(self.wall), copy.deepcopy(self.start), copy.deepcopy(self.events),
                     [dict(row) for row in self.actions])


@dataclass(frozen = True)
class TableCheckpoint:
    """One table's complete reversible rules and stream position, without its bots."""

    env: RiichiEnv
    rotation: SeatRotation
    hand: _Hand
    at: int
    scores: tuple[int, ...]
    dora: tuple[dict, ...]
    next: dict | None


class MahjongLiveTable:
    """A complete table, adopting a real environment immediately after its deal.

    ``play`` commits one wheel step. That step can include a discard and the
    next draw, or a hand's end. Its complete event batch is authoritative; there
    is no synthetic intermediate rules position. After a hand that leaves the
    match going, ``dealing`` holds until ``deal`` gives the next hand its wall.
    """

    def __init__(self, env: RiichiEnv, *, length: str, first_dealer: int):
        rules = table_rules(env)
        if env.game_mode != game_mode(rules, length):
            raise ValueError("The environment's game mode and table length disagree.")
        self.env = env
        self.rotation = SeatRotation(first_dealer, rules)
        self.length = length
        self._at = len(env.mjai_log)
        self._dora: list[dict] = []
        self._next: dict | None = None  # the wheel's start_kyoku for a hand that waits for its wall
        self._hand = self._capture_hand()
        self._scores = list(self._hand.start["scores"])
        self._opening = self._render(self._hand.events, result = None)

    @property
    def rules(self) -> TableRules:
        return self.rotation.rules

    @classmethod
    def dealt(cls, wall: Sequence[int], *, first_dealer: int, length: str) -> MahjongLiveTable:
        """A table playing one hand, East only, or East and South, its first hand dealt from ``wall``, a complete
        wall in the existing wall layout, by ``first_dealer``. Native seat zero still begins East 1."""

        env = _environment(wall_rules(wall), length, RngFactory(0, 0)())
        env.reset(oya = 0, wall = physical_wall(wall, dealer = 0))
        return cls(env, length = length, first_dealer = first_dealer)

    @classmethod
    def from_wall(cls, wall: Sequence[int], *, scores: list[int], length: str, round_: int = 0,
                  honba: int = 0, kyotaku: int = 0) -> MahjongLiveTable:
        """Deal the caller's complete wall in the existing wall layout."""

        rules = wall_rules(wall)
        if len(scores) != rules.players or any(type(score) is not int or score % 100 for score in scores):
            raise ValueError("A table requires one opening score per seat in whole hundreds of points.")
        env = _environment(rules, length, RngFactory(0, 0)())
        env.reset(oya = round_ % rules.players, wall = physical_wall(wall, dealer = round_ % rules.players),
                  round_wind = round_ // rules.players, scores = scores, honba = honba, kyotaku = kyotaku)
        return cls(env, length = length, first_dealer = 0)

    @property
    def over(self) -> bool:
        return self.env.done()

    @property
    def dealing(self) -> bool:
        """A hand has ended, the match goes on, and the next hand waits for ``deal``."""

        return self._next is not None

    def opening(self, names: list[str]) -> list[dict]:
        if len(names) != self.rules.players or not all(isinstance(name, str) for name in names):
            raise ValueError("A game names each player.")
        rule = self.rules.record_rule(east = self.length == "east")
        start = dict(type = "start_game", names = list(names), aka_flag = True, num_players = self.rules.players, rule = rule)
        return [start, *(self.rotation.public_event(event) for event in copy.deepcopy(self._opening))]

    def deciding(self) -> list[int]:
        if self.over:
            raise ValueError("The game is over.")
        if self.dealing:
            raise ValueError("The next hand waits for its wall.")
        return sorted(self.rotation.public_seat(seat) for seat in self.env.active_players)

    def _options(self, seat: int) -> list[ActionChoice]:
        if seat not in self.deciding():
            raise ValueError(f"Seat {seat} does not decide this step.")
        return [ActionChoice(choice.action_id, choice.action, self.rotation.public_event(choice.event))
                for choice in action_choices(self.env, self.rotation.native_seat(seat))]

    def options(self, seat: int) -> list[dict]:
        return [choice.event for choice in self._options(seat)]

    def action_of(self, seat: int, reaction: dict) -> int:
        for choice in self._options(seat):
            if choice.event == reaction:
                return choice.action_id
        raise ValueError(f"Seat {seat} cannot play {reaction} now.")

    def riichi_discards(self, seat: int) -> list[dict]:
        choice = next((choice for choice in self._options(seat) if choice.action_id == Action.RIICHI), None)
        if choice is None:
            return []
        preview = self.env.clone()
        native_seat = self.rotation.native_seat(seat)
        preview.step({native_seat: choice.action})
        return [self.rotation.public_event(choice.event) for choice in action_choices(preview, native_seat)]

    def declaring(self, seat: int) -> bool:
        return bool(self.env.riichi_stage[self.rotation.native_seat(seat)])

    def checkpoint(self) -> TableCheckpoint:
        return TableCheckpoint(self.env.clone(), self.rotation, self._hand.copied(), self._at,
                               tuple(self._scores), tuple(copy.deepcopy(self._dora)), copy.deepcopy(self._next))

    def restore(self, checkpoint: TableCheckpoint) -> None:
        self.env = checkpoint.env.clone()
        self.rotation = checkpoint.rotation
        self._hand = checkpoint.hand.copied()
        self._at = checkpoint.at
        self._scores = list(checkpoint.scores)
        self._dora = list(copy.deepcopy(checkpoint.dora))
        self._next = copy.deepcopy(checkpoint.next)

    def exchange_wall_tiles(self, first: int, second: int) -> None:
        """Exchange two undrawn slots, preserving the finished-hand replay source."""

        wall = self.env.wall
        for slot in (first, second):
            current = slot if slot >= 0 else len(wall) + slot
            if not _DEAD_WALL_TILES <= current < len(wall):
                raise ValueError(f"Wall slot {slot} is not an undrawn live-draw slot.")
        inventory = Counter(wall)
        left, right = wall[first], wall[second]
        source_left, source_right = self._hand.wall.index(left), self._hand.wall.index(right)
        self._hand.wall[source_left], self._hand.wall[source_right] = right, left
        # Reset caches indicators separately. An undrawn live tile can also
        # be a future indicator. Writing env.wall alone leaves that copy stale.
        markers = indicator_slots(self.rules)
        if any(self.rules.wall_size - 1 - index in markers for index in (source_left, source_right)):
            self.env = self._replay_hand(self.length)
            self._at = len(self.env.mjai_log)
        else:
            wall[first], wall[second] = right, left
            self.env.wall = wall
        if Counter(self.env.wall) != inventory:
            raise RuntimeError("A live-wall exchange changed the remaining tile inventory.")

    def play(self, actions: dict[int, int]) -> tuple[list[dict], bool]:
        deciding = self.deciding()
        if sorted(actions) != deciding:
            raise ValueError(f"Seats {deciding} decide this step; actions name {sorted(actions)}.")
        native = {}
        for seat, index in actions.items():
            choices = {choice.action_id: choice.action for choice in self._options(seat)}
            if index not in choices:
                raise ValueError(f"Seat {seat} cannot play rules action {index} now.")
            native[self.rotation.native_seat(seat)] = choices[index]
        pending_kan_doras = self.env.pending_kan_dora_count
        self.env.step(native)
        raw = self.env.mjai_log[self._at:]
        self._at += len(raw)
        if not raw:
            raise RuntimeError("A table decision produced no MJAI events.")
        self._hand.actions.append(native)
        for event in raw:
            if event["type"] in ("start_kyoku", "end_game"):
                break
            self._hand.events.append(event)
        ended = any(event["type"] in ("hora", "ryukyoku") for event in raw)
        result = self._settlement() if ended else None
        start = next((at for at, event in enumerate(raw) if event["type"] == "start_kyoku"), None)
        if start is not None:
            # The wheel's own deal of the next hand is set aside: ``deal`` deals that hand from the caller's wall.
            self._next = copy.deepcopy(raw[start])
            raw = raw[:start]
        events = self._wire(self._render(raw, result = result), pending_kan_doras = pending_kan_doras)
        return [self.rotation.public_event(event) for event in events], self.over

    def deal(self, wall: Sequence[int]) -> list[dict]:
        """Deal the hand the match goes on to from ``wall``, a complete wall in the existing wall layout, and
        return its ``start_kyoku`` and first draw."""

        if self._next is None:
            raise ValueError("No hand waits for its wall.")
        start = self._next
        if wall_rules(wall) != self.rules:
            raise ValueError(f"A wall must contain the complete {self.rules.wall_size}-tile inventory.")
        env = _environment(self.rules, self.length, RngFactory(0, 0)())
        env.reset(oya = start["oya"], wall = physical_wall(wall, dealer = start["oya"]),
                  round_wind = "ESWN".index(start["bakaze"]), scores = list(start["scores"]),
                  honba = start["honba"], kyotaku = start["kyotaku"])
        self.env = env
        self._at = len(env.mjai_log)
        self._next = None
        self._hand = self._capture_hand()
        return [self.rotation.public_event(event) for event in self._render(self._hand.events, result = None)]

    def _capture_hand(self) -> _Hand:
        raw = self.env.mjai_log[-2:]
        if [event["type"] for event in raw] != ["start_kyoku", "tsumo"]:
            raise ValueError("Adopt a table immediately after its deal, then replay through play().")
        hands = self.env.hands
        hands[self.env.current_player].remove(self.env.drawn_tile)
        wall = []
        for start, count in ((0, 4), (4, 4), (8, 4), (12, 1)):
            for offset in self.rules.seats:
                seat = (raw[0]["oya"] + offset) % self.rules.players
                wall.extend(hands[seat][start:start + count])
        wall.extend([self.env.drawn_tile, *reversed(self.env.wall)])
        if sorted(wall) != list(self.rules.identities):
            raise RuntimeError("A dealt table does not contain the full physical inventory.")
        return _Hand(wall, copy.deepcopy(raw[0]), copy.deepcopy(raw), [])

    def _replay_hand(self, length: str) -> RiichiEnv:
        start = self._hand.start
        result = _environment(self.rules, length, RngFactory(0, 0)())
        result.reset(oya = start["oya"], wall = self._hand.wall, round_wind = "ESWN".index(start["bakaze"]),
                     scores = start["scores"], honba = start["honba"], kyotaku = start["kyotaku"])
        for actions in self._hand.actions:
            result.step(actions)
        replayed = [event for event in result.mjai_log if event["type"] not in ("start_game", "end_game")]
        if replayed != self._hand.events:
            raise RuntimeError(f"The replay differs from the authoritative hand: {replayed!r} != {self._hand.events!r}.")
        return result

    def _settlement(self) -> RiichiEnv:
        result = self._replay_hand("single")
        if not result.done():
            raise RuntimeError("The single-hand result replay did not end.")
        scores = list(self._hand.start["scores"])
        for event in self._hand.events:
            if event["type"] == "reach_accepted":
                scores[event["actor"]] -= 1000
            elif event["type"] in ("hora", "ryukyoku"):
                scores = [score + delta for score, delta in zip(scores, event["deltas"])]
        if scores != result.scores():
            raise RuntimeError("The result replay's payments do not equal the authoritative hand's score change.")
        final = list(scores)
        if self.over and self.length != "single":
            final[self.env.ranks().index(1)] += 1000 * result.riichi_sticks
        if final != self.env.scores():
            raise RuntimeError("The result replay's hand scores and leftover deposits disagree with the match.")
        return result

    def _render(self, raw: list[dict], *, result: RiichiEnv | None) -> list[dict]:
        events = []
        for event in raw:
            kind = event["type"]
            if kind == "start_kyoku":
                self._scores = list(event["scores"])
                event = dict(event, tehais = [sorted(hand, key = tile_id) for hand in event["tehais"]])
            elif kind == "reach_accepted":
                self._scores[event["actor"]] -= 1000
                event = dict(event, scores = list(self._scores))
            elif kind == "hora":
                event = self._win(event, result)
                self._scores = list(event["scores"])
            elif kind == "ryukyoku":
                event = self._draw(event, result)
                self._scores = list(event["scores"])
            elif kind == "ankan":
                event = {key: value for key, value in event.items() if key != "pai"}
                event["consumed"] = sorted(event["consumed"], key = tile_id)
            elif kind == "end_game":
                event = dict(event, scores = self.env.scores(), kyotaku = self.env.riichi_sticks)
            events.append(event)
        return events

    def _win(self, event: dict, result: RiichiEnv) -> dict:
        seat = event["actor"]
        win = result.win_results[seat]
        tsumo = seat == event["target"]
        won = result.drawn_tile if tsumo else result.last_discard[1]
        hand = result.hands[seat]
        if tsumo:
            hand.remove(won)
        closed = not any(meld.opened for meld in result.melds[seat])
        full_hand = [*hand, won, *(tile for meld in result.melds[seat] for tile in meld.tiles)]
        counts = Counter(tile // 4 for tile in full_hand)
        counts[30] += len(result.kita_tiles[seat])
        bonuses = {
            _TENHOU_DORA: sum(counts[self.rules.dora(marker // 4)] for marker in result.dora_indicators),
            _TENHOU_URA: sum(counts[self.rules.dora(tile_type(tile_id(marker)))] for marker in event["ura_markers"]),
            _TENHOU_RED: sum(tile_kind(tile) >= 34 for tile in full_hand),
        }
        # RiichiEnv maps both ordinary and extracted dora to Tenhou id 52.
        # Keep the native distinction until their han are counted.
        entries = win.yaku_list()
        if not win.yakuman and {entry.tenhou_id for entry in entries if entry.tenhou_id in bonuses and entry.id != _NATIVE_KITA_DORA} != {
            index for index, count in bonuses.items() if count
        }:
            raise RuntimeError("RiichiEnv's bonus yaku and the physical tile counts disagree.")
        yaku = {}
        for entry in entries:
            index = entry.tenhou_id
            if entry.id == _NATIVE_SEAT_WIND_YAKU:
                index += (seat - self._hand.start["oya"]) % self.rules.players
            elif entry.id == _NATIVE_ROUND_WIND_YAKU:
                index += "ESWN".index(self._hand.start["bakaze"])
            if entry.id == _NATIVE_KITA_DORA:
                han = len(result.kita_tiles[seat])
            elif index in bonuses:
                han = bonuses[index]
            elif index in _TENHOU_ONE_HAN_CONTEXT:
                han = 1
            elif index == _TENHOU_DOUBLE_RIICHI:
                han = 2
            else:
                han = int(_Internal.FAN[int(closed), index])
            yaku[index] = yaku.get(index, 0) + han
        if not win.yakuman and sum(yaku.values()) != win.han:
            raise RuntimeError(f"The rendered yaku {yaku} do not sum to RiichiEnv's {win.han} han.")
        # Only the first winner in claim order collects the hand's honba.
        first = next(play["actor"] for play in self._hand.events if play["type"] == "hora")
        honba = self._hand.start["honba"] if seat == first else 0
        return dict(type = "hora", actor = seat, target = event["target"], pai = TILE_NAMES[tile_kind(won)],
                    tehai = _hand_names(hand), deltas = list(event["deltas"]), scores = result.scores(),
                    ura_markers = list(event["ura_markers"]), fu = None if win.yakuman else win.fu,
                    han = None if win.yakuman else win.han,
                    yaku = [[TENHOU_YAKU[index], None if win.yakuman else yaku[index]] for index in sorted(yaku)],
                    points = self._points(win, honba = honba, tsumo = tsumo, dealer = seat == self._hand.start["oya"]),
                    pao = win.pao_payer)

    def _points(self, win: WinResult, *, honba: int, tsumo: bool, dealer: bool) -> str:
        if tsumo:
            ko = win.tsumo_agari_ko - 100 * honba
            oya = win.tsumo_agari_oya - 100 * honba
            value = f"{ko}点∀" if dealer else f"{ko}-{oya}点"
            basic = (ko if dealer else oya) // 2
        else:
            ron = win.ron_agari - 100 * (self.rules.players - 1) * honba
            value = f"{ron}点"
            basic = ron // (6 if dealer else 4)
        if win.yakuman:
            return f"役満{value}"
        if basic >= 2000:
            return f"{_LIMITS[basic]}{value}"
        return f"{win.fu}符{win.han}飜{value}"

    def _draw(self, event: dict, result: RiichiEnv) -> dict:
        reason = _REASONS[event["reason"]]
        shown = [False] * self.rules.players
        if reason == "kyuushu":
            seat = next(seat for seat, action in self._hand.actions[-1].items()
                        if action.action_type == ActionType.KYUSHU_KYUHAI)
            shown[seat] = True
        elif reason == "four_riichis":
            shown = [True] * self.rules.players
        elif reason == "exhaustive" and any(event["deltas"]):
            shown = [delta > 0 for delta in event["deltas"]]
        elif reason in ("exhaustive", "nagashi", "three_rons"):
            shown = [result.get_observation(seat).is_tenpai for seat in self.rules.seats]
            if reason == "three_rons":
                shown[result.last_discard[0]] = False
        return dict(type = "ryukyoku", reason = reason, deltas = list(event["deltas"]), scores = result.scores(),
                    tehais = [_hand_names(hand) if shown[seat] else None for seat, hand in enumerate(result.hands)])

    def _wire(self, events: list[dict], *, pending_kan_doras: int) -> list[dict]:
        """Tenhou/mahjax kan-indicator order, keeping every other event in place.

        A prior open/added kan's indicator crosses a following kakan's rob
        window, or is dropped if robbed. Before a following ankan it precedes
        the declaration; that closed kan's own indicator still follows it.
        """

        ordered = []
        at = 0
        while at < len(events):
            event = events[at]
            if event["type"] == "ankan" and pending_kan_doras:
                previous = events[at + 1:at + 1 + pending_kan_doras]
                if len(previous) != pending_kan_doras or any(event["type"] != "dora" for event in previous):
                    raise RuntimeError("A prior kan's pending indicators do not immediately follow the closed kan.")
                ordered.extend(previous)
                ordered.append(event)
                at += pending_kan_doras + 1
            else:
                ordered.append(event)
                at += 1
        emitted = []
        if self._dora:
            robbed = any(event["type"] == "hora" or
                         event["type"] == "ryukyoku" and event["reason"] == "three_rons" for event in ordered)
            if not robbed:
                emitted.extend(self._dora)
            self._dora = []
        kakan = False
        for event in ordered:
            kind = event["type"]
            if kind == "kakan":
                kakan = True
            elif kind == "dora" and kakan:
                self._dora.append(event)
                continue
            elif kind in ("tsumo", "ryukyoku") and kakan:
                emitted.extend(self._dora)
                self._dora = []
                kakan = False
            elif kind == "hora" and kakan:
                self._dora = []
                kakan = False
            emitted.append(event)
        return emitted


__all__ = ["MahjongLiveTable", "TENHOU_YAKU", "TableCheckpoint", "private"]
