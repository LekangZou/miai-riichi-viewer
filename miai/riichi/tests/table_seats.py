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
def simulation():
    """Run the real synchronous local Simulator on weight-free native projections."""
    from miai.riichi.worker.branches import Simulator

    from types import SimpleNamespace
    from riichi_runtime.game.mjai_events import private
    from riichi_runtime.game.mjai_tiles import rules_action
    from miai.riichi.tests.outcomes import library

    class RankedSeat:
        def __init__(self, players, *, seat, bot, east):
            self.seat = seat
            self.projector = library().new_projector(players = players, seat = seat, east_only = east, bot = bot)

        def feed(self, events):
            for event in events:
                frame = self.projector.apply(private(event, self.seat))
                if frame is not None:
                    self.options = [choice for _, choice in frame.actions if choice['type'] != 'reach_dahai']

        def choose(self, *, declaring):
            return max(int(rules_action(choice)) for choice in self.options)

        def close(self):
            self.projector.close()

    from functools import partial
    simulator = Simulator({(players, bot): SimpleNamespace(simulation_seat = partial(RankedSeat, players))
                           for players in (3, 4) for bot in library().bots(players)})

    return simulator
