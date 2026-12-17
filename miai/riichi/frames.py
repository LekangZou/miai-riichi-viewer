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
"""The recorded hand at a review frame, shared by editing, simulation and take-over."""

from __future__ import annotations

from dataclasses import dataclass

from riichi_runtime.game.table_rules import TABLES, TableRules

from miai.server.errors import PlayerError


def event_rules(events: list[dict]) -> TableRules:
    """The opening hand has one score per playing seat, as in Riichi runtime history_conflict."""
    scores = events[1].get("scores") if len(events) > 1 else None
    if not isinstance(scores, list) or len(scores) not in TABLES:
        raise PlayerError("log_unreadable", "The opening hand needs one score per playing seat.")
    return TABLES[len(scores)]


@dataclass(frozen = True)
class ReviewFrame:
    events: list[dict]
    at: int  # number of observed events
    first: int  # start_kyoku in the source

    @classmethod
    def read(cls, events: list[dict], at: int) -> ReviewFrame:
        if not events or events[0].get("type") != "start_game" or not 1 < at <= len(events):
            raise PlayerError("branch_unavailable", "The frame must lie inside a recorded hand.")
        boundary = next((index for index in range(at - 1, 0, -1)
                         if events[index].get("type") in ("start_kyoku", "hora", "ryukyoku", "end_kyoku")), None)
        if boundary is None or events[boundary]["type"] != "start_kyoku":
            raise PlayerError("branch_unavailable", "The frame must lie inside an unfinished hand.")
        return cls(events, at, boundary)

    @property
    def point(self) -> int:
        return self.at - self.first + 1

    @property
    def history(self) -> list[dict]:
        """Only real events through the frame; no future draws or reconstructed past."""

        return [self.events[0], *self.events[self.first:self.at]]

    @property
    def record(self) -> list[dict]:
        """The complete hand, needed only to construct a continuing table."""

        end = next((index for index in range(self.at, len(self.events))
                    if self.events[index].get("type") == "end_kyoku"), None)
        if end is None:
            raise PlayerError("branch_unavailable", "The record does not contain the hand's end.")
        return [self.events[0], *self.events[self.first:end + 1]]
