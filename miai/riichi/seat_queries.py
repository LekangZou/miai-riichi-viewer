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
"""Riichi Action turns using the local compiled model and shared seats."""


from riichi_runtime.game.mjai_events import check_stream
from riichi_runtime.rules.errors import MahjongInputError

from miai.riichi.action_inputs import MJAI_HISTORY, player_seat_id
from miai.riichi.messages import SeatCall, SeatChoice, SeatEvents, SeatStart
from miai.riichi.modes import bot_for
from miai.server.action_follow import InvalidInfosetError
from miai.server.errors import PlayerError
from miai.server.inference import ActionQuery, ActionReceipt
from miai.server.seats.identity import seat_request_id
from miai.server.seats.local import ActionSeats


class SeatQueries(ActionSeats):
    async def step(self, query: ActionQuery, *, record_id: str) -> ActionReceipt:
        return ActionReceipt((await self.decide(query, record_id = record_id)).action.event, False)

    async def step_with_options(self, query: ActionQuery, *, record_id: str) -> ActionReceipt:
        """The same step, its answer saying in `meta` what it chose among."""
        chosen = await self.decide(query, record_id = record_id)
        return ActionReceipt(dict(chosen.action.event, meta = dict(
            options = [dict(action = option.event, p = option.probability) for option in chosen.options],
            riichi_discards = [dict(action = option.event, p = option.probability) for option in chosen.riichi_discards])), False)

    async def decide(self, query: ActionQuery, *, record_id: str) -> SeatChoice:
        seat_id = player_seat_id(query.player)
        update = MJAI_HISTORY.parse(query.input)
        starts = MJAI_HISTORY.starts_game(update)
        try:
            check_stream(update.events)
            if starts:
                opening = update.events[0]
                bot = bot_for(opening['num_players'], update.mode)
                args = SeatStart(events = update.events, seat = opening['id'], bot = bot, east = update.east)
            else:
                args = SeatEvents(events = update.events)
        except PlayerError as error:
            raise InvalidInfosetError(error.message) from error
        except MahjongInputError as error:
            raise InvalidInfosetError(str(error)) from error
        call = SeatCall(seat_id = seat_id, request_id = seat_request_id(seat_id, dict(record = record_id)),
                        op = 'start' if starts else 'decide', args = args, remaining_ms = None, origin = 'external')
        chosen = SeatChoice.model_validate(await self.execute(call, record_id))
        if chosen.timed_out or chosen.action is None:
            raise RuntimeError('The Action seat did not return a decision without a time limit.')
        return chosen
