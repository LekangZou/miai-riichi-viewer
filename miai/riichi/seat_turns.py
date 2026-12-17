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
"""Room-owned event cursors and decisions over the one seat decision queue."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Callable, Literal

from miai.riichi.messages import SeatEvents, SeatStart
from miai.riichi.seat_identity import seat_identity
from miai.riichi.seat_tasks import SeatTasks
from miai.server.seats.identity import seat_request_id


@dataclass(frozen = True)
class DecisionCall:
    step: int
    op: Literal['start', 'decide']
    args: SeatStart | SeatEvents
    consumed: int


@dataclass(frozen = True)
class PendingCall:
    call: DecisionCall
    record_id: str


class SeatTurn:
    """One room/game/seat incarnation; the room journal owns its replay cursor."""

    def __init__(self, seat_tasks: SeatTasks, *, room_id: str, game: int, seat: int, bot: str,
                 east: bool, private: Callable[[dict, int], dict], pass_action: int) -> None:
        self.seat_tasks, self.room_id, self.game, self.seat = seat_tasks, room_id, game, seat
        self.bot, self.east, self.private, self.pass_action = bot, east, private, pass_action
        self.incarnation = 0
        self.opening: dict | None = None
        self.hand: list[dict] = []
        self.pending: list[dict] = []
        self.started = False
        self.last: DecisionCall | None = None
        self.answer: dict | None = None
        self.unsettled: PendingCall | None = None

    @property
    def id(self) -> str:
        return seat_identity(self.room_id, self.game, self.seat, self.incarnation)

    def feed(self, events: list[dict]) -> None:
        for source in events:
            event = deepcopy(self.private(source, self.seat))
            if event['type'] == 'start_game':
                if self.opening is not None:
                    raise ValueError('A room seat receives one game opening.')
                self.opening = event
            elif event['type'] == 'start_kyoku':
                self.hand = [event]
            else:
                self.hand.append(event)
            self.pending.append(event)

    def history(self) -> list[dict]:
        if self.opening is None:
            raise ValueError('A seat starts from its real game opening.')
        return deepcopy([self.opening, *self.hand])

    def planned(self, step: int) -> DecisionCall:
        events = deepcopy(self.pending)
        if self.started:
            return DecisionCall(step, 'decide', SeatEvents(events = events), len(events))
        return DecisionCall(step, 'start', SeatStart(events = events, seat = self.seat,
            bot = self.bot, east = self.east), len(events))

    @staticmethod
    def key(call: DecisionCall) -> dict:
        return dict(op = call.op, step = call.step)

    def replayed(self, step: int, *, declaring: bool) -> None:
        """A journalled choice advances only local metadata, never the worker."""
        if self.unsettled is not None:
            raise RuntimeError('Journal replay cannot overtake an unsettled call.')
        if not declaring or not self.started:
            self.last = self.planned(step)
            self.started = True
            self.pending.clear()
        self.answer = None

    def restarted(self, game: int) -> None:
        """Apply one already durable seat_restart record for this game."""
        if game != self.game:
            raise ValueError('The restart record belongs to another room game.')
        self.incarnation += 1
        self.pending = self.history()
        self.started = False
        self.last = self.answer = self.unsettled = None

    async def send(self, pending: PendingCall) -> dict:
        call = pending.call
        return await self.seat_tasks.choose(self.id, seat_request_id(self.id, self.key(call)), call.op, call.args, pending.record_id)

    @staticmethod
    def action(answer: dict) -> dict:
        if answer['timed_out'] or answer['action'] is None:
            raise RuntimeError('An internal table seat did not answer without a model deadline.')
        return answer['action']

    def native(self, answer: dict, *, declaring: bool) -> int:
        action = self.action(answer)
        if declaring:
            discard = action['riichi_discard']
            if type(discard) is not int:
                raise RuntimeError('The declared riichi has no committed speculative discard.')
            return discard
        value = action['native_action']
        if value is None and action['event']['type'] == 'none':
            return self.pass_action
        if type(value) is not int:
            raise RuntimeError('A deciding seat returned no native rules action.')
        return value

    async def choose(self, step: int, *, declaring: bool, record_id: str) -> int:
        if declaring and self.started:
            if self.last is None:
                raise RuntimeError('A riichi discard has no preceding model request.')
            if self.answer is None:
                pending = self.unsettled or PendingCall(self.last, record_id)
                self.unsettled = pending
                self.answer = await self.send(pending)
                self.unsettled = None
            return self.native(self.answer, declaring = True)
        if self.last is not None and self.last.step == step and self.answer is not None:
            return self.native(self.answer, declaring = False)
        pending = self.unsettled or PendingCall(self.planned(step), record_id)
        if pending.call.step != step:
            raise RuntimeError('A new table decision cannot overtake its unsettled predecessor.')
        self.unsettled = pending
        answer = await self.send(pending)
        value = self.native(answer, declaring = False)
        self.started, self.last, self.answer = True, pending.call, answer
        del self.pending[:pending.call.consumed]
        self.unsettled = None
        return value

    async def close(self, step: int, *, record_id: str) -> None:
        """Keep the obligation to close the seat with its pending decision."""
        key = seat_request_id(self.id, dict(op = "close", step = step))
        pending = self.unsettled
        if pending is None:
            await self.seat_tasks.close(self.id, key, record_id)
            return
        await self.seat_tasks.close_after(self.id, key, record_id, decision = seat_request_id(self.id, self.key(pending.call)),
                                          op = pending.call.op, args = pending.call.args, trace = pending.record_id)
        self.unsettled = None
