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
"""User-run bots. A socket carries one private seat, never the room or an Action client."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import math
from typing import Callable

from riichi_runtime.game.mjai_events import EVENT_FIELDS, private
from riichi_runtime.game.mjai_tiles import rules_action
from riichi_runtime.game.seat_common import MahjongAction

from miai.riichi.local.bot_connection import BotError, Connections, Endpoint, catalog, exchange, finite_vector


@dataclass(frozen = True)
class Recommendation:
    event: dict
    probabilities: tuple[float, ...] | None
    pt: tuple[float, ...] | None

    def action(self) -> MahjongAction:
        if self.event['type'] == 'reach_dahai':
            reach = dict(type = 'reach', actor = self.event['actor'])
            discard = dict(self.event, type = 'dahai')
            return MahjongAction(reach, int(rules_action(reach)), int(rules_action(discard)))
        return MahjongAction(self.event, int(rules_action(self.event)), None)


def visible(events: list[dict], seat: int) -> list[dict]:
    """Keep only wire facts. In particular, don't relay the opening's account or room metadata."""
    result = []
    for source in events:
        event = private(source, seat)
        kind = event['type']
        keys = ('actor', 'pai') if kind == 'kita' else EVENT_FIELDS[kind]
        result.append({'type': kind, **{key: event[key] for key in keys}})
    return result


class Extended:
    def __init__(self, socket, session: str, profile: dict, start: dict, role: str, settings: dict) -> None:
        self.socket, self.session, self.profile = socket, session, profile
        self.sequence = 0
        reply = exchange(socket, dict(type = 'open', session = session, profile = profile, start = start,
                                      role = role, east_only = settings['east']))
        if reply != dict(type = 'ready', session = session, profile = profile):
            raise BotError('The bot did not confirm the selected profile.')

    def choose(self, events: list[dict], legal: list[dict]) -> Recommendation:
        self.sequence += 1
        key = dict(session = self.session, seq = self.sequence)
        answer = exchange(self.socket, dict(type = 'decide', **key, events = events, legal = legal))
        chosen, policy = answer.pop('chosen'), answer.pop('policy')
        analysis = answer.pop('analysis')
        pt = None
        if {'kind': 'pt'} in self.profile['analysis']:
            if (not isinstance(analysis, list) or len(analysis) != 1 or not isinstance(analysis[0], dict)
                    or analysis[0].keys() != {'kind', 'values'} or analysis[0]['kind'] != 'pt'
                    or not finite_vector(analysis[0]['values'], len(legal))):
                raise BotError('Expected pt values in legal order.')
            pt = tuple(analysis[0]['values'])
        elif analysis != []:
            raise BotError('The analysis differs from the negotiated profile.')
        if (answer != dict(type = 'decision', **key) or type(answer['seq']) is not int
                or type(chosen) is not int or not 0 <= chosen < len(legal)):
            raise BotError('The bot answered a different decision or chose an illegal action.')
        kind = self.profile['policy']
        if kind == 'choice' and policy == {'kind': 'choice'}:
            return Recommendation(legal[chosen], None, pt)
        if kind != 'full' or policy.keys() != {'kind', 'p'} or policy['kind'] != kind:
            raise BotError('The policy differs from the negotiated profile.')
        p = policy['p']
        if (not isinstance(p, list) or len(p) != len(legal)
                or not all(type(x) in (int, float) and 0 <= x <= 1 for x in p)
                or not math.isclose(math.fsum(p), 1., abs_tol = 1e-5)):
            raise BotError('Expected a distribution over all legal actions.')
        return Recommendation(legal[chosen], tuple(p), pt)

    def finish(self) -> None:
        answer = exchange(self.socket, dict(type = 'close', session = self.session))
        if answer != dict(type = 'closed', session = self.session):
            raise BotError('Unexpected bot close reply.')


class BotSession:
    """Keep only transport state. A broken transport is rebuilt from the committed Riichi runtime hand."""

    def __init__(self, endpoint: Endpoint, profile: dict, new_id: Callable[[], str], connections: Connections) -> None:
        self.endpoint, self.profile, self.new_id = endpoint, profile, new_id
        self.connections = connections
        self.resources = ExitStack()
        self.link: Extended | None = None

    def open(self, settings: dict, role: str) -> None:
        start = dict(type = 'start_game', num_players = self.profile['players'], aka_flag = True, id = settings['seat'])
        ws = self.resources.enter_context(self.connections.connect(self.endpoint))
        if self.profile not in catalog(ws):
            raise BotError('The selected bot revision is not available.')
        self.link = Extended(ws, self.new_id(), self.profile, start, role, settings)

    def decide(self, settings: dict, history: list[dict], delta: list[dict], legal: list[dict],
               *, role: str) -> Recommendation:
        try:
            if self.link is None:
                self.open(settings, role)
                delta = history
            return self.link.choose(visible(delta, settings['seat']), legal)
        except Exception:
            self.close(completed = False)
            raise

    def close(self, *, completed: bool) -> None:
        link, self.link = self.link, None
        with self.resources.pop_all():
            if completed and link is not None:
                link.finish()
