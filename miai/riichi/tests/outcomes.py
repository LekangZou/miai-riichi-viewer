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
"""Predictable outcome distributions for API tests; no checkpoint or strength claim."""

import copy
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import mikiri
from riichi_runtime.native_files import MIKIRI
import numpy as np
from riichi_runtime.outcome_types import MahjongOutcomeSequence
from riichi_runtime.game.table_rules import TABLES


@cache
def library():
    return mikiri.MikiriLibrary(Path(mikiri.__file__).with_name(MIKIRI))


def uniform_outcomes(logits, players):
    rows = logits.shape[:-1]
    tiles = len(TABLES[players].inventory())
    return MahjongOutcomeSequence(logits, np.full((*logits.shape, 32), 1 / 32),
        np.full((*rows, tiles, players - 1, 7), 1 / 7), np.zeros(rows), np.ones(rows))


class FixedReviewModel:
    """Deterministic rows with the native table's vocabulary and tile geometry."""

    def __init__(self, players):
        self.players = players
        self.identity = SimpleNamespace(encoding = TABLES[players].encoding)
        self.library = library()
        self.closed = False

    def require_decoder(self):
        if self.closed:
            raise RuntimeError("The constructed review model is closed.")

    def close(self):
        self.closed = True

    def review_rows(self, cells, masks, ahead):
        logits = np.zeros(masks.shape)
        return uniform_outcomes(logits, self.players), {
            row: (lead, uniform_outcomes(logits[row], self.players)) for row, item in ahead.items()
            if (lead := item.chosen(logits[row])) is not None}


def empty_review():
    """The ReviewedGame contract for queue tests that do not run inference."""

    return SimpleNamespace(decisions = [], tiles = (), issues = ())


def prepared_as_sent(events, seat, *, east):
    """An edited stream's preparation (`edits.prepare`) that finds nothing to complete."""

    from miai.riichi.worker.edits import PreparedHistory

    completed = copy.deepcopy(events)
    return PreparedHistory(completed, dict(belief = "own_draws", fields = []), None)


def scoring(players, mode):
    from miai.riichi.modes import bot_for
    return library().scoring(players, bot_for(players, mode))


def place_points(players, mode):
    return list(scoring(players, mode).place_points)


def sample_payload(game, seat, mode, reviewed, results, *, miai_seats):
    from miai.riichi.reviews import review_payload
    from miai.riichi.modes import bot_for
    return review_payload(game, seat, mode, reviewed, results, miai_seats = miai_seats,
                          bot_name = "Miai " + bot_for(len(game.names), mode), scoring = scoring(len(game.names), mode))
