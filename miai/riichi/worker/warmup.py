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
"""Warm both table variants with anonymized South games before serving."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np

from riichi_runtime.game.review import review
from riichi_runtime.game.tenhou6 import read_tenhou6

from miai.riichi.frames import event_rules
from miai.riichi.model_packages import warmup_routes
from miai.riichi.tables import drawn_branch

log = logging.getLogger("miai.riichi.server")

SAMPLES = (Path(__file__).with_name("warmup_sanma.json"), Path(__file__).with_name("warmup_game.json"))


def samples(*, first_hand: bool):
    for path in SAMPLES:
        record = json.loads(path.read_text(encoding = "utf-8"))
        if first_hand:
            record["log"] = record["log"][:1]
        game = read_tenhou6(record)
        players = event_rules(game.events).players
        yield players, game


def warm_up(models: dict) -> None:
    started = time.perf_counter()
    for players, game in samples(first_hand = False):
        for size, bot in warmup_routes(models):
            if size == players:
                review(game, 0, models[size, bot], bot = bot)
        second = [at for at, event in enumerate(game.events) if event["type"] == "start_kyoku"][1]
        drawn_branch(game.events, second + 6, "recorded-draws", np.random.default_rng(0).permutation)
    log.info("Warmed up both reviews and branches in %.1f s.", time.perf_counter() - started)
