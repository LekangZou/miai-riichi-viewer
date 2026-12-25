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
"""An imported settlement can be displayed without computing its score."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from miai.riichi.action_examples import sanma_record
from miai.riichi.review_requests import recorded_fields
from miai.riichi.reviews import read_game
from miai.riichi.server.review_logs import install_review_logs
from miai.riichi.tests.outcomes import FixedReviewModel
from riichi_runtime.game.review import prepare_review, review_prepared
from riichi_runtime.game.tenhou6 import read_tenhou6


def test_comparison_keeps_yaku_without_han() -> None:
    log = sanma_record()
    log["rule"] = dict(disp = "三南喰赤", aka51 = 0, aka52 = 1, aka53 = 1)
    log["log"][0][-1][2][4:] = ["門前清自摸和", "嶺上開花", "ドラ"]
    game = read_tenhou6(log)

    def payload(review_id: str, *, now: float) -> dict:
        assert (review_id, now) == ("example", 1)
        return dict(events = game.events, results = [hand[-1] for hand in log["log"]], seat = 0, mode = "balanced")

    app = FastAPI()
    app.state.gateway = SimpleNamespace(reviews = SimpleNamespace(payload = payload), clock = lambda: 1)
    install_review_logs(app)
    with TestClient(app) as client:
        response = client.get("/api/review-logs/example")
    assert response.status_code == 200, response.text
    exported = response.json()["log"]
    assert exported["log"] == log["log"]
    assert exported["rule"] == log["rule"]
    assert read_tenhou6(exported).events == game.events


def test_recorded_fields_preserve_an_exporters_original_deal_and_flat_result() -> None:
    source = sanma_record()
    expected = read_tenhou6(source)
    hand, = source["log"]
    hand[4].append(hand[5].pop(0))
    hand[-1:] = hand[-1]
    before = deepcopy(source)
    game = read_tenhou6(recorded_fields(source))
    assert source == before and game.events == expected.events
    assert not game.issues and any(note["kind"] == "deal_14" for note in game.notes)


def test_recorded_fields_keep_the_payment_and_unknown_ending_on_partial_import() -> None:
    source = sanma_record()
    hand, = source["log"]
    hand[-1] = ["  Exhaustive   DRAW ", [0, 0, 0, 0]]
    assert recorded_fields(source)["log"][0][-1] == ["流局", [0, 0, 0, 0]]
    hand[-1] = ["?"]
    assert recorded_fields(source) == source
    hand.pop()
    assert recorded_fields(source) == source


def test_a_game_that_plays_on_below_zero_is_read_with_its_scores() -> None:
    source = sanma_record()
    hand = deepcopy(source["log"][0])
    hand[1][:3] = [-1500, 70500, 36000]
    source["log"].append(hand)
    before = deepcopy(source)
    game = read_game(source)
    assert source == before and not game.issues
    assert [event["scores"] for event in game.events if event["type"] == "start_kyoku"][1] == [-1500, 70500, 36000]


def declaration(points: int, *, declared: bool) -> dict:
    """Seat zero is ready on its first draw and still ready on its second, where it may declare."""
    deals = [[12, 13, 22, 23, 24, 35, 36, 37, 26, 27, 28, 38, 38], [21, 21, 23, 24, 25, 33, 34, 29, 29, 42, 42, 46, 46],
             [31, 32, 33, 34, 18, 18, 37, 17, 39, 43, 43, 47, 47], [11, 16, 13, 24, 25, 26, 37, 38, 39, 44, 44, 45, 46]]
    draws = [[41, 45, 46], [32, 16], [44, 19], [31, 17]]
    discards = [[60, "r60" if declared else 60, 60], [60, 60], [60, 60], [60, 60]]
    hand = [[0, 0, 0], [points, 40000 - points, 30000, 30000], [47], []]
    for seat in range(4):
        hand += [deals[seat], draws[seat], discards[seat]]
    return dict(name = list("ABCD"), rule = dict(disp = "四南喰赤", aka = 1), log = [[*hand, ["流局", [0] * 4]]])


@pytest.mark.parametrize("points", [-1500, 0, 900])
def test_a_riichi_from_below_its_stake_is_judged_where_the_log_declares_it(points: int) -> None:
    model = FixedReviewModel(4)

    def reviewed(log: dict, seat: int) -> list:
        prepared = prepare_review(read_game(log), seat, library = model.library, bot = "B")
        assert not prepared.refusals
        return review_prepared(prepared, model, map_hands = map).decisions

    def offers(decisions: list) -> list[bool]:
        return [any(option.event["type"] == "reach" for option in item.options) for item in decisions]

    played = reviewed(declaration(points, declared = True), 0)
    assert all(item.reason is None and item.played is not None for item in played)
    assert offers(played) == [False, True, False, False]  # the draw before, the declaration, its discard, the draw after
    assert played[1].options[played[1].played].event["type"] == "reach"
    assert not any(offers(reviewed(declaration(points, declared = False), 0)))
    for seat in (1, 2, 3):
        assert all(item.reason is None for item in reviewed(declaration(points, declared = True), seat))


@pytest.mark.parametrize("points", [-1500, 900, 1000])
def test_a_declared_riichi_leaves_the_recorded_table_as_the_model_reads_it(points: int) -> None:
    library = FixedReviewModel(4).library
    riichi, silent = (prepare_review(read_game(declaration(points, declared = declared)), 0, library = library, bot = "B").hands[0]
                      for declared in (True, False))
    declared = riichi.decisions[1].step
    assert (riichi.cells[:declared + 1] == silent.cells[:declared + 1]).all()
    assert (riichi.masks[declared] != silent.masks[declared]).any() == (points < 1000)
