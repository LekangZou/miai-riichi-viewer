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
"""Framework-free phase identities and observation records."""

from typing import NamedTuple
import numpy as np

# Step kinds; claim steps carry what opened them.
TURN = 0
CLAIM_AFTER_DISCARD = 1
CLAIM_AFTER_KAN = 2
HAND_END = 3
NUM_PHASES = 4
# The North-extraction table has an additional public claim phase.
CLAIM_AFTER_KITA = 4

# How a hand ended, on its hand-end step; END_NONE on every other step.
END_NONE = 0
END_RON = 1
END_TSUMO = 2
END_EXHAUSTIVE = 3
END_NAGASHI = 4
END_FOUR_RIICHIS = 5
END_THREE_RONS = 6
END_FOUR_KANS = 7
END_FOUR_WINDS = 8
END_KYUUSHU = 9
NUM_END_KINDS = 10
# How the seat to move came to move: its first draw of a round counts as a draw.
TURN_NONE = 0
TURN_DRAW = 1
TURN_RINSHAN = 2
TURN_CALL = 3
TURN_RIICHI = 4
NUM_TURN_KINDS = 5


class RiichiTracker(NamedTuple):
    """The two per-hand records of Mahjax's token stream the planes read.

    ``after_riichi``/``pre_riichi`` follow ``tokenizer.update``: by seat and
    tile type, a riichi seat's own pre-riichi discards plus every type
    discarded by anyone after its declaration (and its own closed kans then).
    ``kan_hand_red``: by seat and meld slot, an added kan whose red five came
    from the seat's own hand (it counts among that seat's played tiles).
    """

    pre_riichi: np.ndarray  # [4,34] bool
    after_riichi: np.ndarray  # [4,34] bool
    kan_hand_red: np.ndarray  # [4,4] bool


class SafetyTracker(NamedTuple):
    """Safety and pass records for the viewer."""

    after_riichi: np.ndarray  # [4,34] bool, discards from the declaration discard on
    since_discard: np.ndarray  # [4,34] bool, other discards since own last discard
    passed: np.ndarray  # [4,34] bool, recorded passes since own last draw
