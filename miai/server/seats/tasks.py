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
"""Submit an infoset decision and decode committed seat outcomes."""

from __future__ import annotations

import time

from pydantic import TypeAdapter

from miai.server.broker.messages import Message
from miai.server.seats.identity import seat_request_id
from miai.server.seats.messages import (
    InfosetSeatAnswer, InfosetSeatCall, InfosetSeatClose, InfosetSeatInput,
    SeatCapacityRefusal, SeatInputRefusal, SeatStaleRefusal, SeatUnknownRefusal,
)
from miai.server.seats.turns import CommandTurn, Decisions, TableTurn, turn


class SeatCapacityError(RuntimeError):
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        super().__init__("Every player is taken; retry later.")


class SeatInputError(ValueError):
    pass


class SeatUnknownError(SeatInputError):
    def __init__(self, seat_id: str) -> None:
        self.seat_id = seat_id
        super().__init__("This player has no active game; start a new game with this player.")


class SeatStaleError(SeatInputError):
    def __init__(self) -> None:
        super().__init__("This query was superseded by a newer one.")


REFUSAL = TypeAdapter(SeatCapacityRefusal | SeatInputRefusal | SeatUnknownRefusal | SeatStaleRefusal)


def check_decision(seat_id: str, request_id: str, answer: dict) -> None:
    if "failure" in answer:
        raise RuntimeError(f"Seat worker failed: {answer['failure']}")
    if "refusal" in answer:
        refusal = REFUSAL.validate_python(answer)
        if isinstance(refusal, SeatCapacityRefusal):
            raise SeatCapacityError(refusal.capacity)
        if isinstance(refusal, SeatUnknownRefusal):
            raise SeatUnknownError(seat_id)
        if isinstance(refusal, SeatStaleRefusal):
            raise SeatStaleError()
        raise SeatInputError(refusal.reason)
    if answer["request_id"] != request_id:
        raise ValueError("The seat decision has a different identity.")


def infoset_seat_id(target: TableTurn | CommandTurn, seat_id: str) -> str:
    return target.key(dict(seat = seat_id))


class InfosetTasks:
    def __init__(self, decisions: Decisions, *, queue: str, kind: str) -> None:
        self.decisions, self.queue, self.kind = decisions, queue, kind
        self.decision_latency = decisions.latency

    async def choose(self, seat_id: str, infoset: str, record_id: str) -> dict:
        seat_id = infoset_seat_id(turn.get(), seat_id)
        request_id = seat_request_id(seat_id, dict(op = "start", infoset = infoset))
        body = InfosetSeatCall(seat_id = seat_id, request_id = request_id, op = "start",
                               args = InfosetSeatInput(infoset = infoset), remaining_ms = None, origin = "internal")
        message = Message(request_id, record_id, time.time(), self.kind, body, schemas = self.decisions.client.schemas)
        answer = await self.decisions.step(self.queue, message, seat = seat_id)
        check_decision(seat_id, request_id, answer)
        return InfosetSeatAnswer.model_validate(answer).model_dump()

    async def close(self, seat_id: str, record_id: str) -> None:
        seat_id = infoset_seat_id(turn.get(), seat_id)
        request_id = seat_request_id(seat_id, dict(op = "close"))
        body = InfosetSeatCall(seat_id = seat_id, request_id = request_id, op = "close",
                               args = InfosetSeatClose(), remaining_ms = None, origin = "internal")
        message = Message(request_id, record_id, time.time(), self.kind, body, schemas = self.decisions.client.schemas)
        await self.decisions.close(self.queue, message, pending = None)
