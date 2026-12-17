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
import numpy as np

_SEED_UPPER_BOUND = 2 ** 31

class RngFactory:
    def __init__(self, base_seed: int, boundary: int) -> None:
        self._gen = np.random.default_rng(
            np.random.SeedSequence(int(base_seed), spawn_key = (int(boundary),))
        )

    def __call__(self) -> int:
        return int(self._gen.integers(0, _SEED_UPPER_BOUND))
