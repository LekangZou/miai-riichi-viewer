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
"""Static field ownership and geometry for tile/seat/register riichi encodings."""

from dataclasses import dataclass


@dataclass(frozen = True)
class RiichiLayout:
    players: int = 4
    tile_types: tuple[int, ...] = tuple(range(34))
    tile_families: int = 15
    reward_fields: int = 4
    dropped_families: tuple[str, ...] = ()
    kita: bool = False

    def __post_init__(self):
        if self.tile_types != ((0, *range(8, 34)) if self.kita else tuple(range(34))):
            raise ValueError("Riichi layout tile rows must match its full or North-extraction table.")
        if (self.players, self.tile_families, self.reward_fields) != ((3, 10, 3) if self.kita else (4, 15, 4)):
            raise ValueError("Inconsistent riichi table geometry.")

    @property
    def keys(self):
        return len(self.tile_types) + self.players + 1

FOUR_PLAYER_LAYOUT = RiichiLayout()
