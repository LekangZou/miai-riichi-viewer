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
"""Riichi City log ids, as the client copies them."""

import pytest

from miai.riichi.job_events import classify
from miai.riichi.messages import Kind
from miai.riichi.review_requests import RIICHI_CITY, link_in
from miai.riichi.riichi_city import CityLink, parse_link

GAME = "a123456789b123456789"


@pytest.mark.parametrize("text, link", [
    (GAME, CityLink(GAME, None)),
    (GAME + "@0", CityLink(GAME, 0)),
    (f" {GAME}@3\n", CityLink(GAME, 3)),
    (GAME + "@4", None),
    (GAME + "@", None),
    (GAME + "0", None),
    ("2026010112gm-0001-0000-00000001", None),
    (f"https://riichi.miai.moe/r/{GAME}", None),
])
def test_only_what_the_client_copies_is_an_id(text, link):
    assert parse_link(link_in(text)) == link
    if link is not None:
        assert link.share == text.strip()


def test_a_riichi_city_game_is_read_and_reviewed_like_any_import():
    assert classify(Kind.FETCH, RIICHI_CITY) == "fetch_riichi_city"
    assert classify(Kind.PREPARE, RIICHI_CITY) == classify(Kind.REVIEW, RIICHI_CITY) == "review"
