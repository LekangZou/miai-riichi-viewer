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
"""Model-free Action API inputs and recorded-history classification."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from riichi_runtime.game.mjai_events import follows_action
from riichi_runtime.game.mjai_tiles import TILE_NAMES

from miai.riichi.messages import ReviewMode, REVIEW_MODES
from miai.server.action_follow import InvalidInfosetError

MAX_EVENTS = 4096


class MjaiInput(BaseModel):
    model_config = ConfigDict(extra = "forbid", strict = True, frozen = True)

    events: list[dict] = Field(min_length = 1, max_length = MAX_EVENTS)
    mode: ReviewMode = "balanced"
    east: bool = False

    @field_validator('events')
    @classmethod
    def classifier_fields(cls, events: list[dict]) -> list[dict]:
        for event in events:
            if type(event.get('type')) is not str:
                raise ValueError('Each event names its type as a string.')
            if event['type'] == 'start_game':
                players = event.get('num_players')
                if type(players) is not int or players not in REVIEW_MODES or event.get('aka_flag') is not True:
                    raise ValueError('Set num_players to 3 or 4 and aka_flag to true in start_game.')
                if type(event.get('id')) is not int or not 0 <= event['id'] < players:
                    raise ValueError('start_game must name the seat as its id.')
            if 'actor' in event and (type(event['actor']) is not int or not 0 <= event['actor'] < 4):
                raise ValueError('An event actor is a seat from 0 to 3.')
            if 'pai' in event and (type(event['pai']) is not str or event['pai'] not in TILE_NAMES and event['pai'] != '?'):
                raise ValueError('An event pai is an MJAI tile string.')
            if 'tsumogiri' in event and type(event['tsumogiri']) is not bool:
                raise ValueError('An event tsumogiri is a boolean.')
            if 'consumed' in event and (type(event['consumed']) is not list or any(
                    type(tile) is not str or tile not in TILE_NAMES for tile in event['consumed'])):
                raise ValueError('An event consumed is a list of MJAI tile strings.')
        return events


class MjaiHistory:
    # Read two hours before the scoring window for start_game.id. Ordinary
    # games are much shorter: queries have a 10 s floor and players expire
    # after 5 idle minutes. Missing starts remain unclassified, never guessed.
    lookback_seconds = 2 * 3600

    def parse(self, raw: Any) -> MjaiInput:
        try:
            return MjaiInput.model_validate(raw)
        except ValidationError as error:
            raise InvalidInfosetError(f"The input is not {{events, mode, east}}: {error.errors()[0]['msg']}.") from error

    def starts_game(self, update: MjaiInput) -> bool:
        return update.events[0].get("type") == "start_game"

    def resent(self, previous: MjaiInput, update: MjaiInput) -> bool:
        """Never: each input's events are added to the player's game, so the same events again are a later decision."""
        return False

    def followed(self, previous: MjaiInput, answer: dict, update: MjaiInput, start: MjaiInput | None) -> bool | None:
        if start is None:
            return None
        seat = start.events[0].get("id")
        if type(seat) is not int or not 0 <= seat < start.events[0]['num_players']:
            return None
        return follows_action(seat, answer, update.events)


def player_seat_id(player: str) -> str:
    if type(player) is not str or re.fullmatch('[0-9a-f]{32}', player) is None:
        raise InvalidInfosetError('A player key is 32 lowercase hexadecimal characters; take one from POST /api/act/players.')
    return hashlib.sha256(player.encode('ascii')).hexdigest()[:32]


MJAI_HISTORY = MjaiHistory()
