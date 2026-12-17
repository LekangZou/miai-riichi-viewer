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
"""Framework-free Riichi table geometry, shared by records, MJAI and play."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen = True)
class TableRules:
    players: int
    tile_types: tuple[int, ...]
    calls: frozenset[str]
    kita: bool
    starting_points: int
    target_points: int
    display_prefix: str

    @property
    def encoding(self) -> str:
        return f"riichi-{self.players}p-2612"

    @property
    def seats(self) -> range:
        return range(self.players)

    @property
    def wall_size(self) -> int:
        return 4 * len(self.tile_types)

    @property
    def first_hand(self) -> int:
        return self.wall_size - 13 * self.players

    @property
    def live_draws(self) -> int:
        return self.first_hand - 14

    @property
    def replacements(self) -> int:
        return 8 if self.kita else 4

    @property
    def identities(self) -> tuple[int, ...]:
        return tuple(4 * kind + copy for kind in self.tile_types for copy in range(4))

    def inventory(self) -> Counter:
        counts = Counter({kind: 4 for kind in self.tile_types})
        for suit, five in enumerate((4, 13, 22)):
            if five in counts:
                counts[five] -= 1
                counts[34 + suit] = 1
        return counts

    def dora(self, indicator: int) -> int:
        """Follow the cycle of present tile types in this suit or honor group."""
        if indicator < 27:
            start = indicator // 9 * 9
            stop = start + 9
        else:
            start, stop = (27, 31) if indicator < 31 else (31, 34)
        return next((tile for tile in self.tile_types if indicator < tile < stop), start)

    def last_hand(self, *, east: bool) -> int:
        return self.players * (1 if east else 2) - 1

    def last_extra_hand(self, *, east: bool) -> int:
        return self.last_hand(east = east) + self.players

    def record_rule(self, *, east: bool) -> dict:
        return dict(disp = self.display_prefix + ("東喰赤" if east else "南喰赤"), aka = 1)


YONMA = TableRules(4, tuple(range(34)), frozenset(("chi", "pon", "daiminkan")), False, 25000, 30000, "")
SANMA = TableRules(3, (0, *range(8, 34)), frozenset(("pon", "daiminkan")), True, 35000, 40000, "三")
TABLES = {rules.players: rules for rules in (SANMA, YONMA)}


def tenhou_deal(entry: object) -> TableRules | None:
    """Count only deals consistent with their seat slots. The result may be absent."""
    if not isinstance(entry, list) or len(entry) not in (13, 14, 16, 17):
        return None
    scores = entry[1]
    if not isinstance(scores, list):
        return None
    rules = SANMA if len(entry) in (13, 14) or entry[13:16] == [[], [], []] else YONMA
    # A vacant slot can have a padded zero. A player with zero points still has a deal.
    if len(scores) != rules.players and not (rules == SANMA and len(scores) == 4 and scores[3] == 0):
        return None
    for seat in rules.seats:
        deal = entry[4 + 3 * seat]
        if not isinstance(deal, list) or len(deal) not in (13, 14):
            return None
    return rules


def tenhou_table(log: dict) -> TableRules | None:
    """Use a declaration backed by a deal. Undeclared tables need a majority across readable deals."""
    entries = log.get("log")
    if not isinstance(entries, list):
        return None
    deals = Counter(tenhou_deal(entry) for entry in entries)
    rule = log.get("rule")
    disp = rule.get("disp") if isinstance(rule, dict) else None
    if isinstance(disp, str) and "三" in disp:
        return SANMA if deals[SANMA] else None
    if isinstance(disp, str) and "四人" in disp:
        return YONMA if deals[YONMA] else None
    for rules in (SANMA, YONMA):
        if log.get("ratingc") == f"PF{rules.players}":
            return rules if deals[rules] else None
    if deals[SANMA] == deals[YONMA]:
        return None
    return SANMA if deals[SANMA] > deals[YONMA] else YONMA
