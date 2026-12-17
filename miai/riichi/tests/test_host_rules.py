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
"""Exercise the host rules used to compare ambiguous four-player log interpretations."""

import numpy as np

from miai.riichi.tests.test_review_findings import position
from riichi_runtime.game.host.distance import waits
from riichi_runtime.game.host.table import MahjongHostTable
from riichi_runtime.game.mjai_tracker import Tracker, native_mask


def test_four_runs_wait_for_the_single_east():
    hand = np.zeros(34, dtype = np.int32)
    hand[:12] = 1
    hand[27] = 1
    assert np.flatnonzero(waits(hand)).tolist() == [27]


def test_host_projection_with_a_known_hand():
    tracker = Tracker(MahjongHostTable(version = "host"), 0)
    for event in position():
        tracker.feed(event)
    assert tracker.problem is None
    decision = tracker.decision()
    frame = tracker.observe_decision(decision)
    assert frame.cells.shape == (39, 106)
    assert frame.mask.shape == (515,)
    assert np.array_equal(native_mask(tracker.native, decision.lane, frame.mask), decision.mask)
    assert sum(frame.mask) == 13
