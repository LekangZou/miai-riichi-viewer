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
"""Native event projection shared by inference consumers, without a model runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np

from riichi_runtime.mahjax.red_mahjong.action import Action

from .mjai_tiles import reaction, same_event
from .mjai_tracker import AHEAD_CALLS, Tracker

BETWEEN = ("dora", "reach_accepted")


@dataclass
class Projection:
    tracker: Tracker
    hands: list[HandProjection]
    counts: list[int]
    first_problem: str | None


@dataclass
class HandProjection:
    start: int
    stop: int
    index: int
    steps: list = field(default_factory = list)
    decisions: list = field(default_factory = list)
    frames: list = field(default_factory = list)
    problem: str | None = None
    last_decision_position: int | None = None
    # A decision's event index to what each riichi, chi or pon legal at it but not taken by the log would open, read
    # ahead: (action, decision, frame). What the taken one opens is the stream's own next decision.
    ahead: dict = field(default_factory = dict)


def project(events, tracker: Tracker, *, issues, read_ahead: bool) -> Projection:
    """Collect actual frames and unavailable decisions separately, keeping the recorded boundaries.

    ``read_ahead`` also reads, at each judged decision, the step each legal riichi, chi or pon the log did not take
    would open (``HandProjection.ahead``); it is taken while the tracker stands at the decision and is no part of the
    stream. A review reads them; a seat reads its own riichi's only when it answers.
    """
    hands, current, counts, first_problem = [], None, [0], None
    for at, event in enumerate(events):
        position = tracker.observation_position
        expected = tracker.decision()
        recorded = tracker.recorded_decision(event)
        if (current is not None and expected is None and recorded is not None
                and current.last_decision_position != position):
            current.decisions.append((at - 1, recorded, None))
            current.last_decision_position = position
        tracker.feed(event)
        if first_problem is None and tracker.problem is not None:
            first_problem = tracker.problem
        drained = tracker.drain()
        if event["type"] == "start_kyoku":
            if current is not None:
                current.steps += drained  # this boundary can expose the preceding recorded settlement
                current.stop = at
                hands.append(current)
            omitted = sum(issue.reason == "hand_not_rebuilt" and issue.start == issue.stop and issue.start <= at
                          for issue in issues)
            current = HandProjection(at, len(events), len(hands) + omitted)
            drained = []
        if current is None:
            counts.append(0)
            continue
        if tracker.problem is not None:
            current.problem = tracker.problem
            counts.append(len(current.steps))
            continue
        current.steps += drained
        if drained:
            view = tracker.view()
            if view is not None and np.any(view.hand):
                current.frames.append((at, np.flatnonzero(view.hand), len(current.steps) - 1))
        decision = tracker.decision()
        if tracker.observation_position != position and decision is not None and event["type"] not in BETWEEN:
            step = len(current.steps) - 1 if drained else None
            reason = decision.unjudged_reason
            if reason is None and step is None:
                reason = "outside_our_rules"  # a rebuilt state with no native legal option
            for issue in issues:
                if issue.contains(at):
                    reason = reason or issue.reason
                    break
            decision = decision._replace(unjudged_reason = reason)
            current.decisions.append((at, decision, step))
            if read_ahead and step is not None and reason is None:
                answer = next((later for later in events[at + 1:] if later["type"] not in BETWEEN), None)
                legal = [action for action in (Action.RIICHI, *sorted(AHEAD_CALLS)) if decision.mask[action]
                         and not (answer is not None and same_event(reaction(action, decision.view), answer))]
                if legal:
                    current.ahead[at] = tuple((action, *tracker.ahead(decision, action)) for action in legal)
            current.last_decision_position = tracker.observation_position
        counts.append(len(current.steps))
    if current is not None:
        hands.append(current)

    for hand in hands:
        for index, (at, decision, step) in enumerate(hand.decisions):
            answer_at = next((position for position in range(at + 1, len(events))
                              if events[position]["type"] not in BETWEEN), None)
            if answer_at is not None and events[answer_at]["type"] == "end_kyoku":
                issue = next((issue for issue in issues if issue.contains(answer_at)), None)
                if issue is not None:
                    decision = decision._replace(unjudged_reason = decision.unjudged_reason or issue.reason)
            hand.decisions[index] = (at, decision, step)
    return Projection(tracker, hands, counts, first_problem)

