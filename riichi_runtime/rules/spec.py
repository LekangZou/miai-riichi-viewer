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
import math

REWARD_FIELDS = 4

TOKEN_MAX = 12

BAND = (12, 24)
DEFAULT_REWARD = (2, 2, 8, 1)


def check_reward(assignment) -> tuple[int, int, int, int]:
    """A canonical band point as four ints, or ValueError.

    Proportional points pay the same reward but show the actor different
    tokens, so only an objective's canonical representative is an assignment:
    its ratio reduced by the greatest common divisor, scaled to the smallest
    multiple whose sum reaches the band.
    """

    values = tuple(int(value) for value in assignment)
    if len(values) != REWARD_FIELDS:
        raise ValueError(f"A reward assignment has {REWARD_FIELDS} entries; got {assignment!r}.")
    if not all(0 <= value <= TOKEN_MAX for value in values) or not BAND[0] <= sum(values) <= BAND[1]:
        raise ValueError(f"Assignment entries run 0..{TOKEN_MAX} with a sum in {BAND[0]}..{BAND[1]}; got {assignment!r}.")
    reduced = tuple(value // math.gcd(*values) for value in values)
    canonical = tuple(value * -(-BAND[0] // sum(reduced)) for value in reduced)
    if values != canonical:
        raise ValueError(f"{values} pays the same as its canonical representative {canonical}; use that.")
    return values
