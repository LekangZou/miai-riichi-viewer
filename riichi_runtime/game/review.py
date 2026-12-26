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
"""One seat's decisions and observation-by-observation held-tile tables in a recorded game.

The seat's tracker reads the whole game as the seat saw it, so a stream of the seat's own observations (the others'
hands and draws as ``?``) reviews exactly as the complete game, and a stream may stop anywhere: a decision it stops at
has no played option. The policy and outcome reader read each hand's observation stream from an empty temporal cache,
in consecutive pieces. A decision's played option is read from the events that follow it. A claim the seat may have
wanted but a higher claim overrode is unknown: the log does not record it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING

import numpy as np

from riichi_runtime.outcome_types import MahjongOutcomeSequence, MahjongPolicySequence
from riichi_runtime.mahjax.red_mahjong.action import Action
from riichi_runtime.rules.errors import MahjongInputError


from .mjai_events import private
from .table_rules import TABLES
from .recording import UnjudgedSpan
from .mjai_tiles import TILE_NAMES, reaction, same_event, tile_id, rules_action, table_reaction
from .mjai_tracker import AHEAD_CALLS, Decision, action_vocabulary
from .mjai_projection import BETWEEN
from .prepared_review import Ahead, PreparedAhead, PreparedDecision, PreparedHand, PreparedReview

if TYPE_CHECKING:
    from .mikiri_model import MikiriModel
    from .tenhou6 import TenhouGame

_PRIORITY = {"hora": 3, "pon": 2, "daiminkan": 2, "chi": 1}
RIICHI_STAKE = 1000
_POLICY_LOGIT_ERROR = "The policy produced a non-finite legal logit."


class ReviewError(MahjongInputError):
    """The game cannot be reviewed from this seat."""


@dataclass(frozen = True)
class Option:
    action: int  # the rules action
    event: dict  # the MJAI event it is
    probability: float
    classes: tuple[float, ...]  # 32 outcome probabilities in model output order
    reward: float | None  # expected final hanchan reward in model units


@dataclass(frozen = True)
class HeldTile:
    pai: str
    seats: tuple[tuple[float, ...], ...]  # real opponents in turn order; six ron point tiers each


@dataclass(frozen = True)
class Reviewed:
    """A decision. Every option is a move of its own: discarding the drawn tile and discarding a copy of
    it from the hand are two. ``matched`` and ``bad`` are None for a decision not judged: one option, or
    an unknown play. Where a riichi, a chi or a pon is the likeliest option, ``speculative_discards`` are the discards
    it leads to (a riichi's conditional discard or the discard a call owes). They are never judged."""

    at: int  # the index of the event the decision follows
    options: tuple[Option, ...]  # the legal options, likeliest first
    played: int | None  # the played option's index; None where the log cannot tell
    matched: bool | None  # the played move is the likeliest move
    bad: bool | None  # the played move's probability is under BAD_MOVE
    reason: str | None
    speculative_discards: tuple[Option, ...]  # likeliest first; empty unless a riichi, chi or pon is the likeliest option


@dataclass(frozen = True)
class ReviewedGame:
    decisions: list[Reviewed]
    tiles: tuple[tuple[int, tuple[HeldTile, ...]], ...]  # (event index, last observation's held-tile table)
    issues: tuple[UnjudgedSpan, ...] = ()


@dataclass(frozen = True)
class Summary:
    decisions: int  # the judged decisions
    matched: int
    bad: int


BAD_MOVE = 0.01


def summarize(reviewed: list[Reviewed]) -> Summary:
    judged = [item for item in reviewed if item.matched is not None]
    return Summary(len(judged), sum(item.matched for item in judged), sum(item.bad for item in judged))


def _table(game):
    if not game.red:
        raise ReviewError("Only games with red fives can be reviewed.")
    opening = next((event for event in game.events if event["type"] == "start_kyoku"), None)
    if opening is None:
        raise ReviewError("No hand of the recorded game can be rebuilt.", reason = "hand_not_rebuilt")
    return TABLES[len(opening["scores"])]


def _projector(library, rules, seat, east, bot):
    return library.new_projector(players = rules.players, seat = seat, east_only = east, bot = bot)


def history_conflict(completed, seat, *, east, library) -> dict | None:
    """Check the completed private editor history and its final decision."""
    rules = TABLES[len(completed[1]["scores"])]
    projector = _projector(library, rules, seat, east, library.bots(rules.players)[0])
    actions = ()
    try:
        for at, event in enumerate(completed):
            try:
                frame = projector.apply(private(event, seat))
            except RuntimeError:
                return dict(at = at, reason = "history")
            if event["type"] == "reach" and event["actor"] == seat:
                actions = tuple(row for row in actions if row[1]["type"] == "reach_dahai")
            elif frame is not None:
                actions = frame.actions
            elif event["type"] not in BETWEEN:
                actions = ()
        return None if actions else dict(at = len(completed) - 1, reason = "idle")
    finally:
        projector.close()


def check_game(game: TenhouGame, *, library) -> tuple[UnjudgedSpan, ...]:
    """Refuse only unsupported input or a game without any rebuilt hand."""
    rules = _table(game)
    rebuilt = []
    for seat in rules.seats:
        reading = prepare_review(game, seat, library = library, bot = library.bots(rules.players)[0])
        rebuilt.append({hand.index for hand in reading.hands if hand.problem is None})
    if not set.intersection(*rebuilt):
        raise ReviewError("No hand of the recorded game can be rebuilt.", reason = "hand_not_rebuilt")
    return game.issues


def check_review(game: TenhouGame, seat: int, *, library) -> tuple[UnjudgedSpan, ...]:
    return prepare_review(game, seat, library = library, bot = library.bots(_table(game).players)[0]).refusals


def _unavailable_decision(at: int, decision: PreparedDecision) -> Reviewed:
    return Reviewed(at, (), None, None, None, decision.unjudged_reason or "missing_information", ())


def _portable(frame):
    rows = sorted((int(Action.RIICHI if event["type"] == "reach_dahai" else rules_action(event)),
                   index, table_reaction(event)) for index, event in frame.actions)
    return tuple(zip(*rows))


def _inputs(rows):
    if not rows:
        return None, None
    return np.stack([row.cells for row in rows]), np.stack([row.mask for row in rows])


class _HandReader:
    """Prepare a private hand once. Markers never replace the preceding observation."""

    def __init__(self, open_projector, events, issues, seat):
        self.open_projector, self.events, self.issues, self.seat = open_projector, events, issues, seat
        self.projector = open_projector()
        self.rows, self.frames, self.decisions, self.ahead = [], [], [], []
        self.lost = None

    def _unavailable(self, at):
        self.decisions.append(PreparedDecision(at, None, (), (), (), self.lost or "outside_our_rules", ()))

    def _reason(self, at, answer):
        for issue in self.issues:
            if issue.contains(at) or (answer is not None and self.events[answer]["type"] == "end_kyoku"
                                      and issue.contains(answer)):
                return issue.reason
        return None

    def _decision(self, at, frame):
        answer = _answer_at(self.events, at, self.seat)
        reason = self._reason(at, answer)
        actions, vocabulary, events = _portable(frame)
        reads = []
        for action, lead, event in zip(actions, vocabulary, events):
            if reason or action not in AHEAD_CALLS or (answer is not None and same_event(event, self.events[answer])):
                continue
            opened = self.projector.probe(event)
            reads.append(PreparedAhead(len(self.ahead), *_portable(opened), lead))
            self.ahead.append(opened)
        self.decisions.append(PreparedDecision(at, len(self.rows) - 1, actions, vocabulary, events, reason, tuple(reads)))

    def _declaration(self, at):
        previous = self.decisions[-1] if self.decisions else None
        if previous is not None and previous.step is not None and Action.RIICHI in previous.actions:
            rows = []
            for index, event in zip(previous.vocabulary, previous.events):
                if event["type"] == "reach_dahai":
                    discard = dict(event, type = "dahai")
                    rows.append((int(rules_action(discard)), index, discard))
            rows.sort()
            # The declaration has its own decision index but shares the draw's
            # held tiles, predictions and temporal position.
            self.frames.append((at, self.rows[previous.step].held, previous.step))
            reason = self._reason(at, _answer_at(self.events, at, self.seat))
            self.decisions.append(PreparedDecision(at, previous.step, *zip(*rows), reason, ()))
        else:
            self.lost = self.lost or "outside_our_rules"
            self._unavailable(at)

    def _declarable(self, start, at, frame):
        """The draw with riichi among its choices where the log declares it and only our table's limits rule it out:
        some rooms take a riichi from under the stake, or with fewer live tiles than a turn needs. The riichis are
        those of the same hand at the start of a deal; the other choices and what the model reads stay as recorded."""
        answer = _answer_at(self.events, at, self.seat)
        if (answer is None or self.events[answer]["type"] != "reach"
                or any(event["type"] == "reach_dahai" for _, event in frame.actions)):
            return frame
        projector = self.open_projector()
        try:
            for event in self._redealt(start, at):
                opened = projector.apply(private(event, self.seat))
        finally:
            projector.close()
        riichis = tuple(row for row in opened.actions if row[1]["type"] == "reach_dahai")
        mask = frame.mask.copy()
        mask[[index for index, _ in riichis]] = 1
        return replace(frame, mask = mask, actions = tuple(sorted((*frame.actions, *riichis), key = lambda row: row[0])))

    def _redealt(self, start, at):
        """The seat's closed hand at its draw ``at``, dealt to it as the dealer. Its concealed kans come first, each
        completed by one draw, and the recorded draw comes last."""
        opening, held, kans, markers = self.events[start], list(self.events[start]["tehais"][self.seat]), [], []
        for event in self.events[start + 1:at]:
            if event["type"] == "dora":
                markers.append(event)
            if event.get("actor") != self.seat:
                continue
            if event["type"] == "tsumo":
                held.append(event["pai"])
            elif event["type"] in ("dahai", "kita"):
                held.remove(event["pai"])
            elif event["type"] == "ankan":
                kans.append(event)
                for tile in event["consumed"]:
                    held.remove(tile)
        hands = [["?"] * 13 for _ in opening["tehais"]]
        hands[self.seat] = held + [tile for kan in kans for tile in kan["consumed"][:3]]
        yield dict(opening, oya = self.seat, kyoku = self.seat + 1, tehais = hands,
                   scores = [max(score, RIICHI_STAKE) for score in opening["scores"]])
        for kan, marker in zip(kans, markers):
            yield dict(type = "tsumo", actor = self.seat, pai = kan["consumed"][3])
            yield from (kan, marker)
        yield self.events[at]

    def _feed(self, start, at):
        event = self.events[at]
        kind = event["type"]
        own = event.get("actor") == self.seat
        if (event.get("dora_marker") == "?" or (own and kind == "tsumo" and event["pai"] == "?")
                or (kind == "start_kyoku" and "?" in event["tehais"][self.seat])):
            self.lost = "missing_information"
        if self.lost:
            if own and kind in ("tsumo", "pon", "chi", "reach"):
                self._unavailable(at)
            return
        if own and kind in ("chi", "pon", "daiminkan", "hora", "kita", "dahai", "reach", "ankan", "kakan"):
            last = self.decisions[-1] if self.decisions else None
            if last is None or _answer_at(self.events, last.at, self.seat) != at:
                self._unavailable(at - 1)
        try:
            frame = self.projector.apply(private(event, self.seat))
        except RuntimeError as error:
            raise ReviewError(str(error), reason = "hand_not_rebuilt") from error
        if own and kind == "tsumo":
            frame = self._declarable(start, at, frame)
        if own and kind == "reach":
            self._declaration(at)
        if frame is None:
            return
        self.rows.append(frame)
        if frame.held:
            self.frames.append((at, frame.held, len(self.rows) - 1))
        if frame.actions:
            self._decision(at, frame)

    def read(self, start, stop, index):
        try:
            for at in range(start, stop):
                self._feed(start, at)
        except ReviewError as error:
            return PreparedHand(start, stop, index, str(error), None, None, (), (), None, None)
        finally:
            self.projector.close()
        return PreparedHand(start, stop, index, None, *_inputs(self.rows), tuple(self.decisions),
                            tuple(self.frames), *_inputs(self.ahead))


def _refusals(hand, events, seat):
    held = {at: tiles for at, tiles, _ in hand.frames}
    for decision in hand.decisions:
        at = decision.at
        detail = None
        reason = decision.unjudged_reason
        if decision.step is not None:
            options, _ = _decision_options(decision, np.zeros(len(decision.actions)), None, None, None)
            _, played_reason = _played(at, options, events, seat)
            reason = reason or played_reason
            if reason == "outside_our_rules" and events[at]["type"] in ("chi", "pon"):
                answer = _answer_at(events, at, seat)
                if answer is not None:
                    move = events[answer]
                    if (move["type"] == "dahai" and move["actor"] == seat and not move["tsumogiri"]
                            and tile_id(move["pai"]) in held[at] and tile_id(move["pai"]) not in decision.actions):
                        detail = "kuikae"
        if reason is not None:
            yield UnjudgedSpan(at, at + 1, reason, "The recorded decision cannot be judged.", hand.index, detail)


def prepare_review(game: TenhouGame, seat: int, *, library, bot: str) -> PreparedReview:
    # An empty stream has a table assignment but no opening or model inputs.
    rules = _table(game) if game.events else TABLES[len(game.names)]
    if seat not in rules.seats:
        raise ReviewError("Seat outside the recorded table.")
    events = tuple(deepcopy(game.events))
    starts = [at for at, event in enumerate(events) if event["type"] == "start_kyoku"]
    hands, issues = [], list(game.issues)
    refusals = [issue for issue in issues if issue.reason == "ambiguous_record"
                or (issue.reason == "hand_not_rebuilt" and issue.start == issue.stop)]
    for start, stop in zip(starts, [*starts[1:], len(events)]):
        omitted = sum(issue.reason == "hand_not_rebuilt" and issue.start == issue.stop and issue.start <= start
                      for issue in game.issues)
        open_projector = partial(_projector, library, rules, seat, game.east, bot)
        hand = _HandReader(open_projector, events, game.issues, seat).read(start, stop, len(hands) + omitted)
        hands.append(hand)
        if hand.problem is not None:
            issue = UnjudgedSpan(start, stop, "hand_not_rebuilt", hand.problem, hand.index)
            issues.append(issue)
            refusals.append(issue)
        else:
            refusals.extend(_refusals(hand, events, seat))
    return PreparedReview(rules.encoding, seat, rules.players, bot, events, tuple(hands), tuple(issues), tuple(refusals))


@contextmanager
def review_workers(threads: int) -> Iterator[Callable]:
    """Reuse the same threads while the model owns their native workspaces."""
    with ThreadPoolExecutor(max_workers = threads, thread_name_prefix = "mahjong-review") as pool:
        def map_hands(read, hands):
            pending = []
            try:
                for hand in hands:
                    pending.append(pool.submit(read, hand))
                return [future.result() for future in pending]
            except BaseException:
                # Other hands may still be using the model when an earlier one fails.
                for future in pending:
                    future.cancel()
                wait(pending)
                raise

        yield map_hands


def review_prepared(prepared: PreparedReview, model: MikiriModel, *, map_hands: Callable) -> ReviewedGame:
    """Read independent hands with one model and join them in record order before returning or raising."""
    if model.identity.encoding != prepared.encoding:
        raise ValueError('The prepared observation encoding does not match the review model.')
    hands = [hand for hand in prepared.hands if hand.problem is None]
    if not any(hand.decisions for hand in hands):
        return ReviewedGame([], (), prepared.issues)

    physical = {tile: row for row, tile in enumerate(TABLES[prepared.players].inventory())}
    read = partial(_review_hand, prepared, model, physical)
    decisions, tiles = [], []
    for choices, frames in map_hands(read, hands):
        decisions.extend(choices)
        tiles.extend(frames)
    return ReviewedGame(decisions, tuple(tiles), prepared.issues)


def _review_hand(prepared: PreparedReview, model: MikiriModel, physical: dict[int, int],
                 hand: PreparedHand) -> tuple[list[Reviewed], list[tuple[int, tuple[HeldTile, ...]]]]:
    decisions, tiles = [], []
    reading = None
    if hand.cells is not None:
        ahead = {decision.step: Ahead({read.lead: (hand.ahead_cells[read.step],
                                                   hand.ahead_masks[read.step]) for read in decision.ahead},
                                      np.asarray(decision.vocabulary))
                 for decision in hand.decisions if decision.ahead}
        reading, taken = model.review_rows(hand.cells, hand.masks, ahead)
        if isinstance(reading, MahjongOutcomeSequence):
            tiles.extend((at, _held_tiles(held, reading.tiles[step], physical)) for at, held, step in hand.frames)
    options, conditional = {}, {}
    for decision in hand.decisions:
        if decision.step is None:
            continue
        if prepared.events[decision.at]["type"] == "reach":
            options[decision.at] = conditional[decision.step]
            continue
        index = decision.step, np.asarray(decision.vocabulary)
        outcome = (None, None, None) if isinstance(reading, MahjongPolicySequence) else (
            reading.classes[index], reading.value[decision.step], reading.temperature[decision.step])
        choices, discards = _decision_options(decision, reading.logits[index], *outcome)
        options[decision.at] = choices
        if discards:
            conditional[decision.step] = discards
    for decision in hand.decisions:
        if decision.step is None:
            decisions.append(_unavailable_decision(decision.at, decision))
            continue
        choices = options[decision.at]
        discards = conditional[decision.step] if choices[0].action == Action.RIICHI else ()
        item = reviewed_decision(decision.at, choices, decision.unjudged_reason, prepared.events, prepared.seat, discards)
        if decision.step in taken:
            lead, read = taken[decision.step]
            ahead_read = next(ahead_read for ahead_read in decision.ahead if ahead_read.lead == lead)
            vocabulary = np.asarray(ahead_read.vocabulary)
            outcome = (None, None, None) if isinstance(read, MahjongPolicySequence) else (
                read.classes[vocabulary], read.value, read.temperature)
            item = replace(item, speculative_discards = _options(ahead_read.actions, ahead_read.events,
                                                                read.logits[vocabulary], *outcome))
        elif item.reason is None and item.played == 0 and item.options[0].action in AHEAD_CALLS:
            # The log took the likeliest chi or pon: the decision it opened is the stream's own, at its event.
            opened = options.get(_answer_at(prepared.events, decision.at, prepared.seat))
            if opened is not None:
                item = replace(item, speculative_discards = opened)
        decisions.append(item)
    return decisions, tiles


def review(game: TenhouGame, seat: int, model: MikiriModel, *, bot: str) -> ReviewedGame:
    """Judge rebuilt decisions through the public preparation and forward stages."""
    prepared = prepare_review(game, seat, library = model.library, bot = bot)
    return review_prepared(prepared, model, map_hands = map)


def _decision_options(decision, logits, classes, value, temperature):
    """Marginalize atomic declarations, preserving each discard's original outcome and reward."""
    atomic = _options(decision.actions, decision.events, logits, classes, value, temperature)
    selected = np.asarray(decision.actions) == Action.RIICHI
    if not selected.any():
        return atomic, ()
    scores = np.sort(logits[selected].astype(np.float64))[::-1]
    weights = np.exp(scores - scores[0])
    return _declaration_options(atomic, weights / weights.sum())


def policy_options(decision: PreparedDecision, probabilities: tuple[float, ...],
                   pt: tuple[float, ...] | None) -> tuple[tuple[Option, ...], tuple[Option, ...]]:
    """External policy in prepared legal order. Exact zero mass leaves a declaration without conditional odds."""
    p = np.asarray(probabilities, dtype = np.float64)
    if p.shape != (len(decision.actions),) or not np.all(p >= 0) or not np.isclose(p.sum(), 1., rtol = 1e-5):
        raise ValueError("Expected a probability for every legal action.")
    p = p / p.sum()
    if pt is not None and (len(pt) != len(p) or not np.isfinite(pt).all()):
        raise ValueError("Expected a finite value for every legal action.")
    atomic = tuple(Option(decision.actions[i], deepcopy(decision.events[i]), float(p[i]), (),
                          None if pt is None else pt[i])
                   for i in np.argsort(-p, kind = "stable"))
    weights = np.array([item.probability for item in atomic if item.action == Action.RIICHI])
    if not len(weights):
        return atomic, ()
    return _declaration_options(atomic, weights / weights.sum() if weights.sum() else ())


def _declaration_options(atomic, weights):
    declarations = [item for item in atomic if item.event["type"] == "reach_dahai"]
    discards = []
    for weight, option in zip(weights, declarations):
        event = dict(option.event, type = "dahai")
        discards.append(replace(option, action = int(rules_action(event)), event = event, probability = float(weight)))
    outcomes, reward = (), None
    if declarations[0].classes:
        outcomes = tuple(map(float, weights @ np.asarray([option.classes for option in declarations])))
    if len(weights) and declarations[0].reward is not None:
        reward = float(weights @ np.asarray([option.reward for option in declarations]))
    reach = Option(int(Action.RIICHI), dict(type = "reach", actor = declarations[0].event["actor"]),
                   sum(option.probability for option in declarations), outcomes, reward)
    options = [item for item in atomic if item.action != Action.RIICHI]
    options.append(reach)
    options.sort(key = lambda item: -item.probability)
    return tuple(options), tuple(discards)


def _answer_at(events, at: int, seat: int) -> int | None:
    """One claim window can pay several winners. Match the viewer's own win
    wherever it appears, keeping the first claim for a seat that passed."""
    first = None
    for index in range(at + 1, len(events)):
        event = events[index]
        if event["type"] in BETWEEN:
            continue
        if first is None:
            first = index
        if event["type"] != "hora":
            break
        if event["actor"] == seat:
            return index
    return first


def _native_classes(native, lane, classes):
    mapping = action_vocabulary(native, lane)
    # Only legal native ids are consumed. Unmapped ids have no prediction.
    result = np.full((Action.NUM_ACTION + 1, classes.shape[-1]), np.nan, dtype = classes.dtype)
    valid = mapping >= 0
    result[valid] = classes[mapping[valid]]
    return result


def reviewed_decision(at: int, options: tuple[Option, ...], unjudged_reason: str | None, events, seat: int,
              speculative_discards: tuple[Option, ...]) -> Reviewed:
    played, reason = _played(at, options, events, seat)
    reason = unjudged_reason or reason
    matched, bad = _judge(options, played) if reason is None else (None, None)
    return Reviewed(at, options, played, matched, bad, reason, speculative_discards)


def decision_options(decision: Decision, logits: np.ndarray) -> tuple[Option, ...]:
    """The review's native legal options, including separate held and drawn discards.

    Policy-only options carry no decoder predictions.
    Equal logits retain native action order, as the interactive review does.
    """

    legal = np.flatnonzero(decision.mask[:Action.NUM_ACTION])
    events = tuple(reaction(int(action), decision.view) for action in legal)
    return _options(legal, events, logits[legal], None, None, None)


def _options(actions, events, logits: np.ndarray, classes: np.ndarray | None,
             value: float | None, temperature: float | None) -> tuple[Option, ...]:
    """Build review or replay-probe options, copying templates so results cannot mutate their owner.

    Live seats do not call this review helper.
    Options follow descending policy logits even when their probabilities round to the same value.
    Equal logits retain native action order.
    """
    if not np.isfinite(logits).all():
        raise FloatingPointError(_POLICY_LOGIT_ERROR)
    weights = np.exp(logits - logits.max())
    order = np.argsort(-logits, kind = "stable")
    probabilities = weights / weights.sum()
    if classes is not None and not all(np.isfinite(values).all() for values in (classes, value, temperature)):
        raise FloatingPointError("The outcome decoder produced non-finite predictions.")
    rewards = None
    if value is not None:
        logp = logits.astype(np.float64)
        logp -= logp.max()
        logp -= np.log(np.exp(logp).sum())
        x = logp - np.sum(np.exp(logp) * logp)
        rewards = value + temperature * x
    options = tuple(Option(int(actions[index]), deepcopy(events[index]), float(probabilities[index]),
                          () if classes is None else tuple(float(value) for value in classes[index]),
                          None if rewards is None else float(rewards[index]))
                    for index in order)
    return options


def _held_tiles(held, tiles: np.ndarray, physical) -> tuple[HeldTile, ...]:
    if not np.isfinite(tiles).all():
        raise FloatingPointError("The outcome decoder produced non-finite probabilities.")
    return tuple(HeldTile(TILE_NAMES[tile], tuple(tuple(float(value) for value in opponent[1:])
        for opponent in tiles[physical[tile]])) for tile in held)


def _judge(options: tuple[Option, ...], played: int | None) -> tuple[bool | None, bool | None]:
    """Whether the played option is the likeliest, and whether it is a bad move."""

    if played is None or len(options) < 2:
        return None, None
    made = options[played].probability
    return made == max(option.probability for option in options), made < BAD_MOVE


def _played(at: int, options: tuple[Option, ...], events: list[dict], seat: int) -> tuple[int | None, str | None]:
    answer_at = _answer_at(events, at, seat)
    if answer_at is None:
        return None, None  # the stream stops at its decision
    answer = events[answer_at]
    passing = [index for index, option in enumerate(options) if option.action == Action.PASS]
    if not passing:
        # The seat's own turn: the next event is its move.
        # A nine-terminals declaration is recorded as a hand result. The draw
        # identifies the declarer. Match it against the legal options as usual.
        if events[at]["type"] == "tsumo" and answer["type"] == "ryukyoku" and answer.get("reason") == "kyuushu":
            answer = {"actor": events[at]["actor"], **answer}
        for index, option in enumerate(options):
            if same_event(option.event, answer):
                return index, None
        return None, "outside_our_rules"
    if answer.get("actor") == seat and answer["type"] in _PRIORITY:
        for index, option in enumerate(options):
            if same_event(option.event, answer):
                return index, None
        return None, "outside_our_rules"
    if answer["type"] == "ryukyoku" and answer.get("reason") == "three_rons":
        return None, None
    observed = _PRIORITY.get(answer["type"], 0)
    claims = [_PRIORITY[option.event["type"]] for option in options if option.event["type"] in _PRIORITY]
    return (passing[0] if all(claim >= observed for claim in claims) else None), None
