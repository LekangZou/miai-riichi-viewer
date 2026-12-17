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
"""Sample a recorded hand once, before a simulation or take-over becomes durable."""

import random

import numpy as np
from riichi_runtime.game.branch import BranchError, Shuffle, sample_belief

from miai.server.errors import PlayerError


_SYSTEM = random.SystemRandom()


def system_shuffle(items: np.ndarray) -> np.ndarray:
    """A uniform permutation of ``items`` from the operating system's generator."""

    return np.asarray(items)[_SYSTEM.sample(range(len(items)), len(items))]


def draw_deal(record: list[dict], point: int, belief: str, shuffle: Shuffle) -> dict[str, list[int]]:
    """The private completion of this hand, including draw priority under recorded-draws."""

    try:
        return sample_belief(record, point, belief, shuffle).deal
    except BranchError as error:
        raise PlayerError("branch_unavailable", str(error)) from None
