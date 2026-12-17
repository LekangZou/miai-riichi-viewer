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
"""Strict wire schemas for infoset-driven seat workers."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from miai.server.broker.messages import Body, KindSchema, NO_SOURCE, Schemas


class Resume(Body):
    code: str
    created: float
    lane: Literal["drive", "mimic", "policy", "clock"]
    hand: str
    decision: str


class InfosetSeatInput(Body):
    infoset: str = Field(min_length = 1)


class InfosetSeatClose(Body):
    pass


_INFOSET_SEAT_OPERATION_ARGS = {
    "start": InfosetSeatInput,
    "decide": InfosetSeatInput,
    "close": InfosetSeatClose,
}


class InfosetSeatOperation(Body):
    op: Literal["start", "decide", "close"]
    args: InfosetSeatInput | InfosetSeatClose
    remaining_ms: int | None

    @model_validator(mode = "before")
    @classmethod
    def parse_args_for_operation(cls, data):
        if isinstance(data, dict):
            expected = _INFOSET_SEAT_OPERATION_ARGS.get(data.get("op"))
            raw_args = data.get("args")
            if expected is not None and isinstance(raw_args, dict):
                if expected is InfosetSeatClose and raw_args:
                    raise ValueError("The seat close operation takes no arguments.")
                return {**data, "args": expected.model_validate(raw_args)}
        return data

    @model_validator(mode = "after")
    def operation_matches_arguments(self):
        expected = _INFOSET_SEAT_OPERATION_ARGS[self.op]
        if type(self.args) is not expected:
            raise ValueError("The seat operation must match its strict argument schema.")
        return self


class InfosetSeatCall(InfosetSeatOperation):
    seat_id: str = Field(pattern = "^[0-9a-f]{32}$")
    request_id: str = Field(pattern = "^[0-9a-f]{32}$")
    origin: Literal["external", "internal"]


class InfosetSeatAction(Body):
    action: str = Field(min_length = 1)


class InfosetSeatAnswer(Body):
    request_id: str = Field(pattern = "^[0-9a-f]{32}$")
    action: InfosetSeatAction | None
    timed_out: bool


class SeatCapacityRefusal(Body):
    refusal: Literal["capacity"]
    capacity: int = Field(gt = 0)


class SeatUnknownRefusal(Body):
    refusal: Literal["UnknownSeat"]


class SeatStaleRefusal(Body):
    refusal: Literal["stale"]


class SeatInputRefusal(Body):
    refusal: Literal["input"]
    reason: str = Field(min_length = 1)


def infoset_seat_schemas(kind: str) -> Schemas:
    """Declare one seat kind."""
    return Schemas({kind: KindSchema(InfosetSeatCall, "seat", NO_SOURCE)})
