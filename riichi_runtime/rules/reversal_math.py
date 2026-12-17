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
"""Integer overtaking categories shared by host and device projections."""
from __future__ import annotations
import numpy as np
from riichi_runtime.fields import ABSENT_ID
# Category zero means already ahead. Categories 1..15 are increasing base points.
BASE_POINTS = (240, 320, 400, 480, 640, 800, 960, 1280, 1600, 1920, 2000, 3000, 4000, 6000, 8000)
NUM_REVERSAL_CLASSES = 16
DIRECT_RON, OTHER_RON, TSUMO = range(3)


def reversal_classes(
    scores: np.ndarray, dealer: np.ndarray, honba: np.ndarray,
    kyotaku: np.ndarray, start_order: np.ndarray, *, array_module = np,
) -> np.ndarray:
    """Categories [seat, next/across/previous, direct ron/other ron/tsumo].

    Ties favor the earlier starting seat. If a single yakuman cannot pass,
    the category is ABSENT_ID. Already-ahead targets always read zero.
    Scores, honba and kyotaku use Mahjax's native hundred-point units.
    """
    xp = array_module
    num_players = scores.shape[0]
    scores = scores.astype(xp.int32)
    winners = xp.arange(num_players)[:, None]
    targets = (winners + xp.arange(1, num_players)[None]) % num_players
    tie_wins = start_order[winners] < start_order[targets]
    gap = scores[winners] - scores[targets]
    base = xp.asarray(BASE_POINTS)
    single = (base + 99) // 100
    double = (2 * base + 99) // 100
    ron = (base * xp.where(winners == dealer, 6, 4)[..., None] + 99) // 100 + (num_players - 1) * honba
    winner_tsumo = xp.where((winners == dealer)[..., None], (num_players - 1) * double, double + (num_players - 2) * single) + (num_players - 1) * honba
    target_tsumo = xp.where(((winners == dealer) | (targets == dealer))[..., None], double, single) + honba
    # Only winner minus target matters. OTHER_RON's third-seat payer cannot
    # affect this difference; no four-seat settlement vectors are needed.
    gain = xp.stack((xp.broadcast_to(2 * ron, (num_players, num_players - 1, 15)), xp.broadcast_to(ron, (num_players, num_players - 1, 15)),
                      winner_tsumo + target_tsumo), axis = -2) + 10 * xp.asarray(kyotaku, xp.int32)
    final_gap = gap[..., None, None] + gain
    passes = (final_gap > 0) | ((final_gap == 0) & tie_wins[..., None, None])
    category = xp.where(passes.any(axis = -1), 1 + xp.argmax(passes, axis = -1), ABSENT_ID)
    ahead = (gap > 0) | ((gap == 0) & tie_wins)
    return xp.where(ahead[..., None], 0, category).astype(xp.int32)
