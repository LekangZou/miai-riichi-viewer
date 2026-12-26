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
"""Riichi City logs: the id its client copies, with the seat whose view it opens."""

from __future__ import annotations

from dataclasses import dataclass
import re

SHARE = re.compile(r"([a-z0-9]{20})(?:@([0-3]))?")


@dataclass(frozen = True)
class CityLink:
    log_id: str
    seat: int | None  # by the wind the player started on

    @property
    def share(self) -> str:
        return self.log_id if self.seat is None else f"{self.log_id}@{self.seat}"


def parse_link(text: str) -> CityLink | None:
    match = SHARE.fullmatch(text.strip())
    return None if match is None else CityLink(match[1], None if match[2] is None else int(match[2]))
