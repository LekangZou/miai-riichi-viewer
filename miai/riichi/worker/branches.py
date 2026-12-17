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
"""Play a branched hand locally on the review worker's Mikiri model, then return its real log."""

from __future__ import annotations

from contextlib import ExitStack
import logging
import time

from riichi_runtime.game.tenhou6 import tenhou6_log

from miai.riichi.tables import branch_point, play_table

log = logging.getLogger("miai.riichi.server")


class Simulator:
    """Run branch play synchronously on the review worker without touching the interactive seat queue."""

    def __init__(self, models: dict) -> None:
        self.models = models

    def __call__(self, events: list[dict], at: int, deal: dict[str, list[int]], belief: str, bot_id: str, east: bool, *,
                 job_id: str = "", record_id: str = "") -> tuple[dict, dict]:
        started = time.perf_counter()
        _, made = branch_point(events, at, belief, deal)
        table = made.table
        model = self.models[table.rules.players, bot_id]
        history = [dict(made.history[0], names = [f"Miai {bot_id}"] * table.rules.players), *made.history[1:]]
        played = list(history)
        with ExitStack() as stack:
            bots = {}
            for seat in table.rules.seats:
                bot = model.simulation_seat(seat = seat, bot = bot_id, east = east)
                stack.callback(bot.close)
                bots[seat] = bot
                bot.feed(history)
            steps = 0
            over = False
            while not over:
                actions = {seat: bots[seat].choose(declaring = bool(table.declaring(seat)))
                           for seat in table.deciding()}
                step, over = play_table(table, actions)
                steps += 1
                played += step
                for bot in bots.values():
                    bot.feed(step)
        log.info("Simulated a hand locally on the review worker: %d steps in %.1f s.", steps, time.perf_counter() - started)
        return tenhou6_log(played, names = list(played[0]["names"]), east = east), dict(
            at = len(history), belief = belief, deal = deal, sources = list(table.sources))


__all__ = ["Simulator"]
