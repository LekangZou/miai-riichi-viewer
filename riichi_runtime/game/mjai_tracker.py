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
"""One seat's MJAI events replayed through native single-seat rules.

Only the viewing seat's concealed tiles and public actions are retained.
Provider commits supply draws and settlements; no wall or opponent hand is
created, and the observation trace cannot be exported as concrete history.
"""

from __future__ import annotations

from collections import Counter
import copy
from typing import NamedTuple

import numpy as np

from riichi_runtime.viewer_frame import ViewerFrame
from riichi_runtime.rules import action_contract as actions, semantics as rules
from riichi_runtime.rules.errors import MahjongInputError
from .host.seat import MahjongSeatRules, MahjongSeatState, known_tile_counts
from .host import state as mahjax
from .host.tile import River
from riichi_runtime.mahjax.red_mahjong.action import Action

from .information_set import MahjongInformationSet
from .table_config import MahjongTableConfig
from .host.restore import SnapshotContext
from .mjai_tiles import NOOP, WINDS, SeatView, call_action, consumed_tiles, is_self_kan, kan_action, tile_id, tile_type, reaction

from .mjai_events import EVENT_FIELDS, SEATS, check_fields, excerpt


class Desync(MahjongInputError):
    """The public stream contradicts the viewer or native rules."""


IDLE, DEALING, TURN, CLAIM, ENDED, LOST, RESTORING = "idle", "dealing", "turn", "claim", "ended", "lost", "restoring"
_TENPAI_SHOWN = (rules.END_EXHAUSTIVE, rules.END_NAGASHI)
# Every event kind a stream may carry and the fields it must name: a kind outside this table, or one missing a
# field, is refused, never skipped or defaulted.
# The method that plays each kind that moves the hand.
_HANDLERS = {kind: "_start_kyoku" if kind == "start_kyoku" else f"_on_{kind}" for kind in (
    "start_kyoku", "tsumo", "dahai", "reach", "chi", "pon", "daiminkan", "ankan", "kakan", "dora", "hora", "ryukyoku",
    "end_kyoku")}
# The actions a captured legal set may offer, and the fields each names.
_LEGAL_FIELDS = {
    "dahai": ("actor", "pai", "tsumogiri"), "reach": ("actor",), "hora": ("actor", "target"),
    "chi": ("actor", "target", "pai", "consumed"), "pon": ("actor", "target", "pai", "consumed"),
    "daiminkan": ("actor", "target", "pai", "consumed"), "ankan": ("actor", "consumed"),
    "kakan": ("actor", "pai"), "ryukyoku": (), "none": (),
}


def served_mask(native: MahjongSeatRules, lane: MahjongSeatState, mask: np.ndarray) -> np.ndarray:
    """A native legal mask in the seat model's tile-keyed vocabulary."""

    return actions.vocabulary_mask(lane, native.seat, mask, array_module = np)


# The calls whose discard is read ahead: every chi and pon. A kan draws a replacement tile first.
AHEAD_CALLS = frozenset((Action.PON, Action.PON_RED, *range(Action.CHI_L, Action.CHI_R_RED + 1)))


def native_mask(native: MahjongSeatRules, lane: MahjongSeatState, served: np.ndarray) -> np.ndarray:
    """A served legal mask read back onto native ids (the inverse of ``served_mask`` on legal choices)."""

    ids = actions.vocabulary_to_mahjax(lane, native.seat, np.flatnonzero(served), array_module = np)
    if (ids < 0).any():
        # A -1 would index the last native id (NOOP) and silently drop the decision.
        raise ValueError("A served legal action has no native id in this state.")
    mask = np.zeros(Action.NUM_ACTION + 1, dtype = bool)
    mask[ids] = True
    return mask


def action_vocabulary(native: MahjongSeatRules, lane: MahjongSeatState) -> np.ndarray:
    """Model action ids per native action (-1 when unmapped)."""

    return np.asarray(actions.mahjax_action_map(lane, native.seat, array_module = np))


def native_logits(native: MahjongSeatRules, lane: MahjongSeatState, logits: np.ndarray) -> np.ndarray:
    """The seat model's logits read back onto native ids: each native id takes its vocabulary action's logit and a
    native id with no action in this state gets ``-inf``."""

    logits = np.asarray(logits)
    served = action_vocabulary(native, lane)
    result = np.full(Action.NUM_ACTION + 1, -np.inf, dtype = logits.dtype)
    valid = served >= 0
    result[np.flatnonzero(valid)] = logits[served[valid]]
    return result


class Decision(NamedTuple):
    """A step the seat decides, and what its answer is written from. ``mask`` is over native ids whatever the
    model's vocabulary; the step the model reads carries the mask in its own (``MahjongSeatRules.observe``)."""

    lane: MahjongSeatState
    view: SeatView
    mask: np.ndarray
    unjudged_reason: str | None = None


class Tracker:
    """Feed one seat's MJAI events; drain its observation steps, idle ones included.

    A stream the rules cannot follow (``Desync``) loses the hand in progress:
    the tracker stays silent until the next ``start_kyoku`` and says why in
    ``problem``.

    Every observation retains the provider's actual scores, including a
    large first-place lead.
    """

    def __init__(self, table: MahjongTableConfig, seat: int):
        self.table = table
        self.seat = seat
        self.problem: str | None = None
        self.problem_reason: str | None = None
        self.observation_reason: str | None = None
        self.observation_position = 0
        self.hand_ordinal = 0
        self.native = table.seat_rules(seat)
        self._steps: list[ViewerFrame] = []
        self._mode = IDLE
        self._lane = None  # the current turn, or the hand-end lane awaiting its scores
        self._mask = None  # the seat's mask in the last step taken
        self._kyoku = None
        self._doras: list[int] = []
        self._tile_limits = np.array([3 if tile in (4, 13, 22) else 1 if tile >= 34 else 4 for tile in range(37)])
        self._events: list[dict] = []
        self._end_observed = False
        self.restored: SnapshotContext | None = None
        self._clear_claim()

    def _retire_opened(self) -> None:
        self._opened = None  # the frozen emitted-row seat state (turn or claim) before trailing dora/reach_accepted
        self._opened_restored = None
        self._opened_reason = None

    def _clear_claim(self) -> None:
        self._opening = None  # (seat, action, the tiles it plays)
        self._claim = None  # the claim step's lane
        self._retire_opened()
        self._call = None  # an open kan read from the stream, carried out with its replacement draw
        self._winners: list[int] = []
        self._revealed: dict[int, list[int]] = {}
        self._won_tile: int | None = None
        self._scores: list[int] | None = None  # absolute totals explicitly supplied by the source
        self._delta_scores: list[int] | None = None  # settlement accumulated from recorded payments
        self._drawn = None  # a ryukyoku's deltas (or None for an abortive one), in a tuple
        self._draw_reason: int | None = None
        self._draw_shown: np.ndarray | None = None

    # ----- the stream -----

    def feed(self, event: dict) -> None:
        try:
            kind = check_fields(event, EVENT_FIELDS, "stream event", error_type = Desync)
        except Desync as error:
            if isinstance(event, dict) and event.get("type") in ("hora", "ryukyoku"):
                self.observation_reason = self.observation_reason or ("hand_not_rebuilt" if event["type"] == "hora" else "missing_information")
                return
            self._lose(f"{error!r} at {excerpt(event)}", reason = error.reason)
            return
        if kind == "observed_decision":
            if self.restored is None or set(event) != {"type", "event", "legal"} or event["event"].get("type") == kind:
                raise Desync("Observed decision requires one real event in an explicitly restored hand.")
            before = len(self._steps)
            self.feed(event["event"])
            if self.problem is None and self.observation_reason is None and len(self._steps) > before:
                self._constrain(event["legal"])
            return
        if kind == "restore_kyoku":
            self.restored = self.table.snapshot_context(event["snapshot"], self.seat)
            self._lane, self._mode = self.restored.lane, RESTORING
            self._kyoku = None
            self._doras = self.restored.doras.copy()
            self._steps = []
            self._events = []
            self.problem = None
            self.problem_reason = None
            self._clear_claim()
            self._validate_tiles(self._lane)
            return
        if kind == "end_game":
            self._mode, self._lane = IDLE, None
            self._events = []
            self._retire_opened()
            return
        if kind == "start_game":
            return
        if self._mode in (IDLE, LOST) and kind != "start_kyoku":
            # A game's opening names its players and changes no seat register; a lost hand waits for a new deal.
            return
        try:
            if kind == "start_kyoku":
                hands = event["tehais"]
                if (not isinstance(hands, list) or len(hands) != SEATS
                        or not isinstance(hands[self.seat], list) or len(hands[self.seat]) != 13):
                    raise Desync("Opening tehais must contain four seats and the viewer's thirteen-tile hand.")
                for name in hands[self.seat]:
                    tile_id(name)
                if event["dora_marker"] != "?":
                    tile_id(event["dora_marker"])
            if "consumed" in EVENT_FIELDS[kind]:
                count = {"chi": 2, "pon": 2, "daiminkan": 3, "ankan": 4}[kind]
                if not isinstance(event["consumed"], list) or len(event["consumed"]) != count:
                    raise Desync(f"{kind} consumed must contain {count} tiles.")
            if self._mode == RESTORING and kind in ("tsumo", "dahai", "reach", "chi", "pon", "daiminkan", "ankan", "kakan"):
                self._lane = self.restored.anchor(event)
                self._mode = RESTORING if kind == "tsumo" else TURN
                if kind in ("chi", "pon", "daiminkan"):
                    self._claim, self._mode = self._lane, CLAIM
                    self._opening = (int(event["target"]), tile_id(event["pai"]), Counter([tile_id(event["pai"])]))
            if self.restored is not None and kind in ("tsumo", "dahai", "reach", "reach_accepted", "chi", "pon", "daiminkan", "ankan", "kakan"):
                self.restored.note(event, self._claim if self._mode == CLAIM else self._lane)
            if kind == "reach_accepted":
                self._on_reach_accepted(event)
            else:
                getattr(self, _HANDLERS[kind])(event)
            lane = self._claim if self._mode == CLAIM else self._lane
            if lane is not None and (not self.can_observe() or kind == "dora" or (kind == "end_kyoku" and not self._end_observed)):
                self._validate_tiles(lane)
            observed = copy.deepcopy(event)
            if kind == "start_kyoku":
                observed["tehais"] = [observed["tehais"][self.seat] if seat == self.seat else ["?"] * 13
                                       for seat in range(SEATS)]
            elif kind == "tsumo" and observed["actor"] != self.seat:
                observed["pai"] = "?"
            self._events.append(observed)
        except MahjongInputError as error:
            self._lose(f"{error!r} at {excerpt(event)}", reason = error.reason)

    def read_position(self, snapshot: dict) -> SnapshotContext:
        """Validate a stated position against this seat, without entering it."""

        return self.table.snapshot_context(snapshot, self.seat)

    def hand_trace(self, snapshot: dict) -> list[dict]:
        """The observed events of the position's hand; empty when none is in progress."""

        first = self._events[0] if self._events else None
        if (first is None or first["type"] != "start_kyoku" or self._mode not in (DEALING, TURN, CLAIM)
                or any(first[key] != snapshot[key] for key in ("bakaze", "kyoku", "honba"))):
            return []
        return copy.deepcopy(self._events)

    def adopt_completion(self, completion: list[dict], position: SnapshotContext, snapshot: dict, belief: str) -> bool:
        """Play a named belief's events through the rules; whether they reached the position.

        The caller supplies the belief's events; this class has no belief and
        no way to fill a history of its own. A completion arrives only where
        every register the position states agrees; nothing is kept of one that
        does not.
        """

        kept = dict(self.__dict__)
        kept["_steps"], kept["_doras"], kept["_events"] = list(self._steps), list(self._doras), list(self._events)
        for event in completion:
            self.feed(event)
            if self._mode == LOST:
                break
        lane = self._claim if self._mode == CLAIM else self._lane
        if self._mode not in (TURN, CLAIM) or not self._states_position(lane, snapshot):
            self.__dict__.update(kept)
            return False
        position.adopt_belief(belief)
        self.restored = position
        return True

    def _states_position(self, lane, snapshot: dict) -> bool:
        """Whether the hand played so far is the snapshot's position: round, sticks, scores, indicators, the own hand,
        and every seat's river (tiles, stated cut flags, riichi) and melds."""

        # Snapshots state accepted deposits. Project the native claim register
        # to that boundary without committing acceptance before a possible ron.
        lane = self.native.accept_riichi(lane)
        state = lane.game.round_state
        registers = (int(state.round), int(state.dealer), int(state.honba), int(state.kyotaku),
                     (np.asarray(state.score).astype(np.int64) * 100).tolist(), self._doras)
        stated = (4 * WINDS.index(snapshot["bakaze"]) + snapshot["kyoku"] - 1, snapshot["oya"], snapshot["honba"],
                  snapshot["kyotaku"], list(snapshot["scores"]), [tile_id(tile) for tile in snapshot["dora_markers"]])
        held = np.asarray(lane.game.players.hand_with_red)[self.seat]
        own = Counter({tile: int(count) for tile, count in enumerate(held) if count})
        if registers != stated or own != Counter(tile_id(name) for name in snapshot["hand"]):
            return False
        riichi = np.asarray(lane.game.players.riichi)
        for seat, (river, melds, player) in enumerate(zip(*self._public_seats(), snapshot["players"], strict = True)):
            uncalled = [cut for cut in river if not cut["called"]]
            riichi_at = next((index for index, cut in enumerate(uncalled) if cut["riichi"]), None)
            flags = player.get("tsumogiri")
            stated_melds = sorted((meld["kind"], sorted(meld["tiles"]), meld["target"], meld["called"])
                                  for meld in player["melds"])
            if ([cut["pai"] for cut in uncalled] != player["river"] or bool(riichi[seat]) != player["riichi"]
                    or riichi_at != player["riichi_at"] or sorted(melds) != stated_melds
                    or (flags is not None and [cut["tsumogiri"] for cut in uncalled] != flags)):
                return False
        return True

    def _public_seats(self) -> tuple[list[list[dict]], list[list[tuple]]]:
        """Every seat's discards (called or not) and melds, as this hand's events show them."""

        rivers, melds, declared = [[] for _ in range(SEATS)], [[] for _ in range(SEATS)], set()
        for event in self._events:
            kind, actor = event["type"], event.get("actor")
            if kind == "reach":
                declared.add(actor)
            elif kind == "dahai":
                rivers[actor].append(dict(pai = event["pai"], tsumogiri = event["tsumogiri"], riichi = actor in declared,
                                          called = False))
                declared.discard(actor)
            elif kind in ("chi", "pon", "daiminkan"):
                rivers[event["target"]][-1]["called"] = True
                melds[actor].append((kind, sorted([*event["consumed"], event["pai"]]), event["target"], event["pai"]))
            elif kind == "ankan":
                melds[actor].append(("ankan", sorted(event["consumed"]), None, None))
            elif kind == "kakan":
                pon = next(meld for meld in melds[actor] if meld[0] == "pon" and tile_type(tile_id(meld[3])) == tile_type(tile_id(event["pai"])))
                melds[actor][melds[actor].index(pon)] = ("kakan", sorted([*pon[1], event["pai"]]), pon[2], pon[3])
        return rivers, melds

    def drain(self) -> list[ViewerFrame]:
        steps, self._steps = self._steps, []
        return steps

    def _constrain(self, legal: list[dict]) -> None:
        """Use the producer's captured legal set; never a later live window."""
        if not isinstance(legal, list):
            raise Desync("Observed legal actions must be an action list.")
        for candidate in legal:
            check_fields(candidate, _LEGAL_FIELDS, "legal decision action", error_type = Desync)
        if self._mode not in (TURN, CLAIM):
            if legal:
                raise Desync("A decision has no live restored phase.")
            return
        lane = self._claim if self._mode == CLAIM else self._lane
        view = self._view(lane)
        mask = np.zeros(NOOP + 1, dtype = bool)
        self.restored.allowed_reach = []
        for candidate in legal:
            kind = candidate["type"]
            if kind == "dahai":
                action = Action.TSUMOGIRI if candidate["tsumogiri"] else tile_id(candidate["pai"])
            elif kind == "reach":
                action = Action.RIICHI
            elif kind == "hora":
                action = Action.TSUMO if candidate["target"] == self.seat else Action.RON
            elif kind in ("chi", "pon", "daiminkan"):
                action = call_action(kind, tile_id(candidate["pai"]), [tile_id(t) for t in candidate["consumed"]])
            elif kind in ("ankan", "kakan"):
                action = kan_action(tile_id(candidate["pai"] if kind == "kakan" else candidate["consumed"][0]))
            elif kind == "ryukyoku":
                action = Action.KYUUSHU
            else:  # none: the contract admits no other kind
                action = Action.PASS
            if kind == "dahai":
                held = int(view.hand[tile_id(candidate["pai"])])
                if candidate["tsumogiri"]:
                    if view.drawn != tile_id(candidate["pai"]) or held < 1:
                        raise Desync("Observed draw-discard is not the actual held draw.")
                elif held - int(view.drawn == tile_id(candidate["pai"])) < 1:
                    raise Desync("Observed hand-discard is not held separately from the draw.")
            if kind in ("chi", "pon", "daiminkan", "ankan"):
                consumed = Counter(tile_id(t) for t in candidate["consumed"])
                if any(int(view.hand[t]) < count for t, count in consumed.items()):
                    raise Desync("Observed claim consumes unheld tiles.")
            expected = reaction(action, view)
            for key in ("actor", "target", "pai", "tsumogiri", "consumed"):
                if key in expected:
                    a, b = expected[key], candidate.get(key)
                    if (sorted(a) != sorted(b) if key == "consumed" and isinstance(b, list) else a != b):
                        raise Desync(f"Observed action contradicts restored {key}.")
            if not bool(np.asarray(lane.game.players.legal_action_mask)[self.seat, action]):
                continue  # these are our next choices, not committed recorded actions
            if kind == "reach":
                self.restored.allowed_reach.append(candidate)
            mask[action] = True
        if not mask.any():
            if legal:
                raise Desync("No offered action is legal in the rebuilt state.")
            mask[NOOP] = True
        rows = np.array(lane.game.players.legal_action_mask)
        rows[self.seat] = mask[:NOOP]
        game = mahjax._replace_state(lane.game, legal_action_mask = rows)
        if self._mode == CLAIM:
            self._claim = lane._replace(game = game)
        else:
            self._lane = lane._replace(game = game)
        if self._opened is not None:
            opened_rows = np.array(self._opened.game.players.legal_action_mask)
            opened_rows[self.seat] = mask[:NOOP]
            self._opened = self._opened._replace(
                game = mahjax._replace_state(self._opened.game, legal_action_mask = opened_rows),
            )
        self._mask = mask
        if self._steps:
            self._steps[-1] = self._steps[-1]._replace(mask = served_mask(
                self.native, self._opened if self._opened is not None else (self._claim if self._mode == CLAIM else self._lane),
                mask))

    @property
    def lost(self) -> bool:
        """Whether this hand cannot supply a decision until a new deal."""

        return self._mode == LOST

    def information_set(self) -> MahjongInformationSet | None:
        """A live private register/current-hand trace, never a hidden allocation.

        A committed open kan awaits its replacement draw; partial indicator
        batches and hand settlements likewise do not open a forecast yet.
        """

        if (not self.can_observe() or self.restored is not None or self._mode not in (TURN, CLAIM)
                or self._call is not None or self._winners or self._drawn is not None):
            return None
        lane = self._apply_indicators(self._claim if self._mode == CLAIM else self._lane)
        opening = lane if self._opened is None else copy.deepcopy(self._opened)
        return MahjongInformationSet(lane, tuple(self._doras), tuple(copy.deepcopy(self._events)),
                                     opening_state = opening)

    def decision(self) -> Decision | None:
        """The seat's open decision on the last step taken, if it has one.

        A win or a draw announced on that step answered it: the hand is ending,
        on a claim (a ron) as on a turn (a tsumo or nine terminals).
        """

        if self._winners or self._drawn is not None:
            return None
        if self._mode == TURN and int(self._lane.focus) == self.seat:
            lane = self._opened if self._opened is not None else self._lane
        elif self._mode == CLAIM and self._call is None:
            lane = self._opened if self._opened is not None else self._claim
        else:
            return None
        if self._mask[NOOP] or self._mask[Action.DUMMY]:
            return None
        reason = self._opened_reason if self._opened is not None else self.observation_reason
        return Decision(lane, self._view(lane), self._mask, reason)

    def view(self) -> SeatView | None:
        """The seat's own hand and public board, including steps with no decision.

        Between hands there is no current hand to report.
        """

        lane = self._claim if self._mode == CLAIM else self._lane
        return None if lane is None else self._view(lane)

    def observe_decision(self, decision: Decision) -> ViewerFrame:
        """Encode the current decision without advancing the observation trace."""

        restored = self._opened_restored if self._opened is not None and decision.lane is self._opened else self.restored
        return self._observe_with(decision.lane, restored)

    def recorded_decision(self, event: dict) -> Decision | None:
        """The recorded own action can answer a decision absent from our legal set."""
        decision = self.decision()
        if decision is not None:
            return decision
        lane = self._opened if self._opened is not None else (self._claim if self._mode == CLAIM else self._lane)
        own = event.get("actor") == self.seat and event.get("type") in (
            "dahai", "reach", "chi", "pon", "daiminkan", "ankan", "kakan", "hora")
        if own and lane is not None and not self.lost:
            reason = self._opened_reason if self._opened is not None else self.observation_reason
            return Decision(lane, self._view(lane), np.zeros(NOOP + 1, dtype = bool),
                            reason or "outside_our_rules")
        return None

    def after_riichi(self, decision: Decision) -> tuple[Decision, ViewerFrame]:
        """The step a riichi declared now would lead to, without declaring it.

        Akagi wants the declaration and the tile it discards in one reaction.
        """

        return self.ahead(decision, Action.RIICHI)

    def ahead(self, decision: Decision, action: int) -> tuple[Decision, ViewerFrame]:
        """The step ``action`` taken now would lead to, without taking it: the discard a riichi, a chi or a pon owes,
        which nothing unknown comes before (a kan's replacement draw would). A decision still open on its frozen
        row is taken from the lane as it now stands, past any trailing marker."""

        current = self._claim if self._mode == CLAIM else self._lane
        base = current if self._opened is not None and decision.lane is self._opened else decision.lane
        if action == Action.RIICHI:
            lane = self.native.declare_riichi(base, self.seat)
        elif action in AHEAD_CALLS:
            lane = self.native.call(base, self.seat, action, consumed_tiles(action, decision.view))
        else:
            raise ValueError("Only a riichi, a chi or a pon is read ahead.")
        lane = self._apply_indicators(lane)
        step = self._observe(lane)
        return Decision(lane, self._view(lane), native_mask(self.native, lane, step.mask)), step

    def abandon(self, problem: str) -> None:
        """Give up the hand in progress; the next ``start_kyoku`` starts over."""

        if self._mode != IDLE:
            self._lose(problem)

    # ----- hands -----

    def _lose(self, problem: str, *, reason: str = "other") -> None:
        self.problem = problem
        self.problem_reason = reason
        self._mode, self._lane = LOST, None
        self._events = []
        self._clear_claim()

    def _start_kyoku(self, event: dict) -> None:
        self.restored = None
        if (type(event["oya"]) is not int or not 0 <= event["oya"] < SEATS
                or type(event["kyoku"]) is not int or not 1 <= event["kyoku"] <= 4
                or event["bakaze"] not in tuple(WINDS)
                or type(event["honba"]) is not int or event["honba"] < 0
                or type(event["kyotaku"]) is not int or event["kyotaku"] < 0):
            raise Desync("Invalid public round metadata.")
        scores = event["scores"]
        if not isinstance(scores, list) or len(scores) != 4 or any(type(v) is not int for v in scores):
            raise Desync("Opening scores must be four integer point totals.")
        score = np.asarray([points / 100 for points in scores], dtype = np.float32)
        if self._mode in (TURN, CLAIM) and (self._winners or self._drawn is not None):
            try:
                self._on_end_kyoku(event)  # a stream that ends its hands without end_kyoku
            except Desync as error:
                self.problem = f"{error!r} at the end of the hand before {event}"
                self.problem_reason = error.reason
        if self._mode == ENDED and not self._end_observed and self.can_observe():
            # The step that shows the finished hand carries the scores the next hand opens with.
            self._take(self._lane._replace(game = mahjax._replace_state(self._lane.game, score = score)))
        self._end_observed = False
        self.problem = self.problem_reason = self.observation_reason = None
        # A scoreless end above still needs the old hand's registers. Only
        # after settling it may the hot trace become this hand alone.
        self._events = []
        self.hand_ordinal += 1
        self._clear_claim()
        self._lane = None
        self._kyoku = copy.deepcopy(event)
        self._kyoku["tehais"] = [self._kyoku["tehais"][self.seat] if seat == self.seat else ["?"] * 13
                                 for seat in range(SEATS)]
        self._mode = DEALING

    def _deal(self, first_draw: int | None, actor: int) -> None:
        event = self._kyoku
        dealer, kyoku, wind = int(event["oya"]), int(event["kyoku"]), WINDS.index(event["bakaze"])
        if actor != dealer:
            raise Desync("The dealer draws the hand's first tile.")
        try:
            hand = [tile_id(name) for name in event["tehais"][self.seat]]
        except MahjongInputError as error:
            raise Desync(f"The seat's own deal is not in the stream: {error}") from None
        dora = -1 if event["dora_marker"] == "?" else tile_id(event["dora_marker"])
        if dora < 0:
            self.observation_reason = self.observation_reason or "missing_information"
        round_ = 4 * wind + kyoku - 1
        honba = int(event["honba"])
        lane = self.native.deal(
            hand, dealer = dealer, first_dealer = (dealer - (kyoku - 1)) % SEATS, round_ = round_,
            honba = honba, kyotaku = int(event["kyotaku"]), score = [points / 100 for points in event["scores"]],
            dora = dora, reward = self.table.reward, east = self.table.east,
        )
        lane = self.native.draw(lane, actor, first_draw)
        self._doras = [dora]
        self._enter_turn(lane)

    # ----- stepping -----

    def _observe_with(self, lane, restored: SnapshotContext | None) -> ViewerFrame:
        if self.native.version == actions.VERSION:
            cells, globals_, mask, visible = self.native.observe_with_inventory(lane)
            self._validate_tiles(lane, visible)
        else:
            cells, globals_, mask = self.native.observe(lane)
            self._validate_tiles(lane)
        if restored is not None and restored.believed is None:
            cells, globals_ = restored.mask_observation(cells, globals_)
        return ViewerFrame(cells, globals_, mask)

    def _observe(self, lane) -> ViewerFrame:
        return self._observe_with(lane, self.restored)

    def _take(self, lane) -> None:
        step = self._observe(lane)
        self._mask = self.native.native_action_mask(lane)
        self._steps.append(step)

    def _apply_indicators(self, lane):
        """The announced markers are public now, independently of native reveal timing."""

        state = lane.game.round_state
        markers = np.full_like(state.dora_indicators, -1)
        markers[:min(len(markers), len(self._doras))] = self._doras[:len(markers)]
        return lane._replace(game = mahjax._replace_state(lane.game, dora_indicators = markers))

    def can_observe(self) -> bool:
        return (self.observation_reason is None and self.problem is None
                and (self._mask is None or self._mask.any()))

    def _enter_turn(self, lane) -> None:
        self._clear_claim()
        self._lane, self._mode = self._apply_indicators(lane), TURN
        self._mask = self.native.native_action_mask(self._lane)
        if not self._mask.any():
            self.observation_reason = self.observation_reason or "outside_our_rules"
        self._opened = self._lane
        self._opened_restored = copy.deepcopy(self.restored)
        self._opened_reason = self.observation_reason
        self.observation_position += 1
        if self.can_observe():
            self._take(self._lane)

    def _turn_of(self, actor: int):
        """The turn lane ``actor`` acts in, closing a claim step nobody answered."""

        if self._mode == CLAIM:
            self._lane = self.native.close_claim(self._claim)
            self._clear_claim()
            self._mode = TURN
        elif self._mode == TURN and actor != int(self._lane.focus):
            raise Desync("A play by a seat whose turn it is not.")
        if self._lane is None:
            raise Desync("An action has no recorded opening state.")
        self._lane = self._lane._replace(focus = np.int32(actor), phase = np.int32(rules.TURN))
        return self._lane

    def _open(self, lane, actor: int, action: int, tiles: list[int]) -> None:
        self._opening = (actor, action, Counter(tiles))
        self._claim = self._apply_indicators(lane)
        self._mode = CLAIM
        self._mask = self.native.native_action_mask(self._claim)
        if not self._mask.any():
            self.observation_reason = self.observation_reason or "outside_our_rules"
        self._opened = self._claim
        self._opened_restored = copy.deepcopy(self.restored)
        self._opened_reason = self.observation_reason
        self.observation_position += 1
        if self.can_observe():
            self._take(self._claim)

    def _close(self, actor: int, *, call = None, draw: int | None = None):
        _, action, _ = self._opening
        call = call or self._call
        lane = self._claim
        replacement = is_self_kan(action) or (call is not None and call[1] == Action.OPEN_KAN)
        if call is not None:
            seat, answer, consumed = call
            lane = self.native.call(lane, seat, answer, consumed)
            if answer != Action.OPEN_KAN:
                return self._apply_indicators(lane)
        else:
            lane = self.native.close_claim(lane)
        return self._apply_indicators(self.native.draw(lane, actor, draw, replacement = replacement))

    # ----- events inside a hand -----

    def _on_tsumo(self, event: dict) -> None:
        actor = int(event["actor"])
        draw = tile_id(event["pai"]) if actor == self.seat and event["pai"] != "?" else None
        if actor == self.seat and draw is None:
            self.observation_reason = self.observation_reason or "missing_information"
        if self._mode == DEALING:
            self._deal(draw, actor)
        elif self._mode == CLAIM:
            # After a discard nobody claimed the next seat draws; after a kan, or an open kan's call, its maker draws
            # the replacement.
            opener, action, _ = self._opening
            drawer = self._call[0] if self._call is not None else opener if is_self_kan(action) else (opener + 1) % SEATS
            if actor != drawer:
                raise Desync("A draw by a seat whose turn it is not.")
            self._enter_turn(self._close(actor, draw = draw))
        elif self._mode == RESTORING:
            # A real draw closes any pre-import kan claim. Every indicator
            # already received is public now, including one received while
            # the imported phase was still unknown.
            game = mahjax._replace_state(self._lane.game, n_kan_doras = np.asarray(len(self._doras) - 1, dtype = self._lane.game.round_state.n_kan_doras.dtype))
            self._enter_turn(self._apply_indicators(self.native.draw(self._lane._replace(game = game), actor, draw)))
        else:
            raise Desync("A draw while a seat is still to play.")

    def _on_dahai(self, event: dict) -> None:
        actor, tile, tsumogiri = int(event["actor"]), tile_id(event["pai"]), event["tsumogiri"]
        lane = self._turn_of(actor)
        if tsumogiri and int(lane.turn_kind) == rules.TURN_CALL:
            raise Desync("The discard after chi or pon comes from the hand: there is no draw.")
        lane = self.native.discard(lane, actor, tile, tsumogiri)
        self._open(lane, actor, Action.TSUMOGIRI if tsumogiri else tile, [tile])

    def _on_reach(self, event: dict) -> None:
        actor = int(event["actor"])
        lane = self.native.declare_riichi(self._turn_of(actor), actor)
        self._enter_turn(lane)

    def _on_reach_accepted(self, event: dict) -> None:
        lane = self._claim if self._mode == CLAIM else self._lane
        if lane is None:
            raise Desync("An accepted declaration has no recorded hand.")
        actor = event["actor"]
        game, pl = lane.game, lane.game.players
        declared = np.array(pl.riichi_declared)
        declared[actor] = not bool(pl.riichi[actor])
        # The event states acceptance; the native routine owns its effects.
        last = game.round_state.last_player
        lane = self.native.accept_riichi(lane._replace(game = mahjax._replace_state(
            game, last_player = np.int8(actor), riichi_declared = declared)))
        game = mahjax._replace_state(lane.game, last_player = last)
        if "scores" in event:
            scores = event["scores"]
            if not isinstance(scores, list) or len(scores) != SEATS or any(type(value) is not int for value in scores):
                raise Desync("Accepted declaration scores must contain four integer point totals.")
            game = mahjax._replace_state(game, score = np.asarray(scores, dtype = np.float32) / 100)
        lane = lane._replace(game = game)
        if self._mode == CLAIM:
            self._claim = lane
        else:
            self._lane = lane
        self.observation_position += 1

    def _self_kan(self, actor: int, tiles: list[int], *, added: bool) -> None:
        lane = self._turn_of(actor)
        lane = self.native.kan(lane, actor, tiles, added = added)
        self._open(lane, actor, kan_action(tiles[0]), tiles)

    def _on_ankan(self, event: dict) -> None:
        self._self_kan(int(event["actor"]), [tile_id(name) for name in event["consumed"]], added = False)

    def _on_kakan(self, event: dict) -> None:
        self._self_kan(int(event["actor"]), [tile_id(event["pai"])], added = True)

    def _read_call(self, event: dict):
        lane = self._claim if self._mode == CLAIM else self._lane
        if lane is None:
            raise Desync("A call has no recorded opening state.")
        source = event["target"]
        count = int(lane.game.players.discard_counts[source])
        river = River.decode_river(np.asarray(lane.game.players.river))
        if count == 0 or int(river[0, source, count - 1]) != tile_id(event["pai"]) or river[2, source, count - 1]:
            raise Desync("The call has no matching unclaimed recorded discard.", reason = "hand")
        self._claim = lane._replace(focus = np.int32(event["target"]), claim_tile = np.int32(tile_id(event["pai"])))
        self._opening = (event["target"], tile_id(event["pai"]), Counter([tile_id(event["pai"])]))
        self._mode = CLAIM
        tiles = [tile_id(name) for name in event["consumed"]]
        return int(event["actor"]), call_action(event["type"], tile_id(event["pai"]), tiles), tiles

    def _on_chi(self, event: dict) -> None:
        call = self._read_call(event)
        lane = self._close(call[0], call = call)
        self._enter_turn(lane)

    _on_pon = _on_chi

    def _on_daiminkan(self, event: dict) -> None:
        # The kan draws its replacement tile inside the claim step: wait for the draw.
        self._call = self._read_call(event)
        self._retire_opened()

    def _on_dora(self, event: dict) -> None:
        tile = -1 if event["dora_marker"] == "?" else tile_id(event["dora_marker"])
        self._doras.append(tile)
        if tile < 0 or len(self._doras) > 5:
            self.observation_reason = self.observation_reason or "missing_information"
        if self._mode in (TURN, CLAIM):
            lane = self._claim if self._mode == CLAIM else self._lane
            lane = self._apply_indicators(lane)
            if self._mode == CLAIM:
                self._claim = lane
            else:
                self._lane = lane
            if self._opened is None:
                self._mask = self.native.native_action_mask(lane)
            self.observation_position += 1
            # An indicator inside an already-open decision joins the next
            # actual frame; it never creates a second frame of that decision.

    def _on_hora(self, event: dict) -> None:
        self._retire_opened()
        actor, target = event["actor"], event["target"]
        if event.get("pai") == "?":
            self.observation_reason = self.observation_reason or "missing_information"
        if actor == target:
            lane = self._turn_of(actor)
        else:
            lane = self._claim if self._mode == CLAIM else self._lane
            if lane is None:
                raise Desync("A win has no recorded opening state.")
            tile = tile_id(event["pai"]) if "pai" in event and event["pai"] != "?" else int(lane.claim_tile)
            self._claim = lane._replace(focus = np.int32(target), claim_tile = np.int32(tile))
            self._opening = (target, tile, Counter([tile]))
            self._mode = CLAIM
            lane = self._claim
        if "pai" in event and event["pai"] != "?":
            self._won_tile = tile_id(event["pai"])
        if "tehai" in event:
            count = int(lane.game.players.hand_counts[actor]) - int(actor == target)
            self._read_reveal(actor, event["tehai"], count)
        if "scores" in event:
            self._read_scores(event["scores"])
        elif "deltas" in event:
            self._read_deltas(event["deltas"], lane)
        if actor not in self._winners:
            self._winners.append(actor)

    def _read_scores(self, scores: object) -> None:
        if (not isinstance(scores, list) or len(scores) != SEATS
                or any(type(score) is not int for score in scores)):
            self.observation_reason = self.observation_reason or "missing_information"
            return
        self._scores = list(scores)
        self._delta_scores = None

    def _read_deltas(self, deltas: object, lane) -> None:
        if not isinstance(deltas, list) or len(deltas) != SEATS or any(type(value) is not int for value in deltas):
            self.observation_reason = self.observation_reason or "missing_information"
            return
        before = self._delta_scores if self._delta_scores is not None else self._scores
        if before is None:
            before = [round(float(value) * 100) for value in lane.game.round_state.score]
        self._delta_scores = [score + delta for score, delta in zip(before, deltas, strict = True)]

    def _read_reveal(self, seat: int, names: object, count: int) -> None:
        if not isinstance(names, list) or len(names) != count:
            self.observation_reason = self.observation_reason or "missing_information"
            return
        try:
            self._revealed[seat] = [tile_id(name) for name in names]
        except MahjongInputError:
            self.observation_reason = self.observation_reason or "missing_information"

    def _on_ryukyoku(self, event: dict) -> None:
        self._retire_opened()
        reasons = {"exhaustive": rules.END_EXHAUSTIVE, "nagashi": rules.END_NAGASHI,
                   "kyuushu": rules.END_KYUUSHU, "four_winds": rules.END_FOUR_WINDS,
                   "four_riichis": rules.END_FOUR_RIICHIS, "four_kans": rules.END_FOUR_KANS,
                   "three_rons": rules.END_THREE_RONS}
        self._draw_reason = reasons.get(event.get("reason"))
        if self._draw_reason is None:
            self.observation_reason = self.observation_reason or "missing_information"
        if "tehais" in event:
            hands = event["tehais"]
            if not isinstance(hands, list) or len(hands) != SEATS:
                self.observation_reason = self.observation_reason or "missing_information"
                hands = [None] * SEATS
            self._draw_shown = np.zeros(SEATS, dtype = bool)
            for seat, names in enumerate(hands):
                if names is None:
                    continue
                lane = self._claim if self._mode == CLAIM else self._lane
                self._read_reveal(seat, names, int(lane.game.players.hand_counts[seat]))
                self._draw_shown[seat] = True
        if "scores" in event:
            self._read_scores(event["scores"])
        elif "deltas" in event:
            lane = self._claim if self._mode == CLAIM else self._lane
            if lane is not None:
                self._read_deltas(event["deltas"], lane)
        self._drawn = (event.get("deltas"),)

    def _on_end_kyoku(self, event: dict) -> None:
        if self._mode not in (TURN, CLAIM):
            return
        if self._winners:
            lane = self._win()
        elif self._drawn is not None:
            lane = self._draw()
        else:
            lane = self._claim if self._mode == CLAIM else self._lane
            lane = self.native.finish_unknown(lane)
            self.observation_reason = self.observation_reason or "missing_information"
        self._lane = self._shown(lane)
        settlement = self._delta_scores if self._delta_scores is not None else self._scores
        if settlement is not None:
            score = np.asarray([points / 100 for points in settlement], dtype = np.float32)
            self._lane = self._lane._replace(game = mahjax._replace_state(self._lane.game, score = score))
        self._mask = self.native.native_action_mask(self._lane)
        try:
            self._validate_tiles(self._lane)
        except Desync:
            self.observation_reason = self.observation_reason or "missing_information"
            self._revealed.clear()
            self._lane = lane  # keep the mechanically rebuilt play prefix, not an impossible result annotation
        # Delta-derived totals update the register without advancing the wire's
        # terminal observation before the next source opening supplies scores.
        if (self._scores is not None or (self._drawn is not None and self._drawn[0] is None
                                        and self._draw_reason is not None)) and self.can_observe():
            self._take(self._lane)
            self._end_observed = True
        self._clear_claim()
        self._mode = ENDED

    # ----- hand ends -----

    def _win(self):
        lane = self._lane if self._mode == TURN else self._claim
        return self._apply_indicators(self.native.finish_win(lane, self._winners, tsumo = self._mode == TURN))

    def _draw(self):
        lane = self._lane if self._mode == TURN else self._claim
        return self.native.finish_draw(lane, reason = self._draw_reason)

    def _shown(self, lane):
        """The hand-end lane showing only the public reveals and the known hand."""

        ended = int(lane.ended)
        own = bool(lane.shown[self.seat])
        shown = np.zeros(SEATS, dtype = bool)
        won_tile = int(lane.won_tile)
        if ended in (rules.END_RON, rules.END_TSUMO):
            shown[self._winners] = True
            if self._won_tile is not None:
                won_tile = self._won_tile
            elif ended == rules.END_TSUMO and self._winners[0] != self.seat:
                won_tile = -1
        elif ended in (rules.END_KYUUSHU, rules.END_THREE_RONS):
            shown = np.array(lane.shown)
        elif ended == rules.END_FOUR_RIICHIS:
            shown[:] = True
        elif self._drawn is not None:
            deltas = self._drawn[0]
            if ended == rules.END_EXHAUSTIVE and deltas is not None:
                # Noten payments name the tenpai seats; none are paid when all or none are.
                shown[:] = [delta > 0 for delta in deltas] if any(deltas) else own
            elif ended in _TENPAI_SHOWN:
                shown[self.seat] = own
        if self._draw_shown is not None:
            shown = self._draw_shown
        hands = np.full((SEATS, 37), -1, dtype = np.int8)
        hands[shown] = 0  # a disclosed seat whose provider omitted its tile identities
        hands[self.seat] = np.asarray(lane.game.players.hand_with_red)[self.seat]
        types = np.array(lane.game.players.hand)
        for seat, hand in self._revealed.items():
            closed = hand + ([won_tile] if ended == rules.END_TSUMO and won_tile >= 0 else [])
            hands[seat] = np.bincount(closed, minlength = 37)
            types[seat] = np.bincount([tile_type(tile) for tile in closed], minlength = 34)
        game = mahjax._replace_state(
            lane.game, hand_with_red = np.asarray(hands, dtype = lane.game.players.hand_with_red.dtype), hand = types,
        )
        return lane._replace(game = game, shown = np.array(shown, dtype = bool), won_tile = np.int32(won_tile))

    def _validate_tiles(self, lane, visible: np.ndarray | None = None) -> None:
        pl = lane.game.players
        if visible is None:
            visible = np.asarray(known_tile_counts(lane, np.int32(self.seat)))
        visible = visible + np.bincount([tile for tile in self._doras if tile >= 0], minlength = 37)
        if (visible > self._tile_limits).any() or (np.asarray(pl.hand_with_red)[self.seat] < 0).any() or (np.asarray(pl.hand_counts) < 0).any():
            raise Desync("Known tiles and public reveals exceed one tile inventory.", reason = "copies")

    def _view(self, lane) -> SeatView:
        game = lane.game
        state, players = game.round_state, game.players
        return SeatView(
            seat = self.seat, hand = np.array(np.asarray(players.hand_with_red)[self.seat]),
            drawn = int(state.last_draw), target = int(state.target), source = int(state.last_player),
            pon = np.array(np.asarray(players.pon)[self.seat]), melds = np.array(np.asarray(players.melds)[self.seat]),
        )
