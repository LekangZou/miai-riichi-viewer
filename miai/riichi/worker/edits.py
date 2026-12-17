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
"""Prepare one ordered editor history for ordinary seat replay and review.

Public event order, cut flags and known concealed sources are immutable.
Only unknown own tile sources are completed by the explicitly selected role.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from riichi_runtime.game.mjai_history import OwnDraws
from riichi_runtime.game.review import history_conflict
from mikiri import MikiriLibrary
from riichi_runtime.rules.errors import MahjongInputError

from miai.riichi.edit_requests import checked_stream


@dataclass(frozen = True)
class PreparedHistory:
    events: list[dict]
    completion: dict | None
    conflict: dict | None


def prepare(events: object, seat: int, *, east: bool, library: MikiriLibrary) -> PreparedHistory:
    """Complete only unknown own sources, then validate the same ordinary stream inference reads."""

    record = checked_stream(events, seat)
    try:
        completed = OwnDraws(record, seat, Counter(record[-1]["tehai"]), None).fill_ordered(seat)
        if completed is None:
            return PreparedHistory([], None, dict(at = len(record) - 1, reason = "history"))
        completion = completed[-1].pop("completion")
        conflict = history_conflict(completed, seat, east = east, library = library)
        if conflict is not None:
            return PreparedHistory([], None, conflict)
    except MahjongInputError as error:
        return PreparedHistory([], None, dict(at = len(record) - 1, reason = error.reason))
    return PreparedHistory(completed, completion, None)
