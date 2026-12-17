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
"""Read one private seat's recorded actions with an external policy, without a decoder."""

from __future__ import annotations

from typing import Callable

from riichi_runtime.game.prepared_review import PreparedReview
from riichi_runtime.game.review import ReviewedGame, policy_options, reviewed_decision

from miai.riichi.local.bots import BotSession


def review_policy(bot: BotSession, prepared: PreparedReview, *, east: bool,
                  progress: Callable[[int, int], None]) -> ReviewedGame:
    settings = dict(seat = prepared.seat, east = east)
    events = prepared.events
    total = sum(len(hand.decisions) for hand in prepared.hands if hand.problem is None)
    completed = 0
    result = []
    for hand in prepared.hands:
        if hand.problem is not None:
            continue
        start = hand.start
        discards = ()
        try:
            for decision in hand.decisions:
                at = decision.at
                if events[at]['type'] == 'reach' and discards:
                    choices, discards = discards, ()
                else:
                    answer = bot.decide(settings, list(events[hand.start:at + 1]), list(events[start:at + 1]),
                                        list(decision.events), role = 'review')
                    start = at + 1
                    probabilities = answer.probabilities
                    if probabilities is None:
                        probabilities = tuple(float(move == answer.event) for move in decision.events)
                    choices, discards = policy_options(decision, probabilities, answer.pt)
                following = discards if choices[0].event['type'] == 'reach' else ()
                result.append(reviewed_decision(at, choices, decision.unjudged_reason, events, prepared.seat, following))
                completed += 1
                progress(completed, total)
        except BaseException:
            bot.close(completed = False)
            raise
        bot.close(completed = True)
    return ReviewedGame(result, (), prepared.issues)
