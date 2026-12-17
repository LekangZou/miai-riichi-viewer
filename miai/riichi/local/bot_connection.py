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
"""Connect the desktop settings, table and review to the same user-selected bot."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from ipaddress import ip_address
import json
import math
import socket
import sys
from threading import Lock
from typing import Iterator

from websockets.exceptions import WebSocketException
from websockets.sync.client import ClientConnection, connect

from miai.server.broker.compute_time import external_wait


class BotError(RuntimeError):
    """The chosen engine failed to fulfil its protocol."""


@dataclass(frozen = True)
class Endpoint:
    protocol: str
    host: str
    port: int
    model: str

    @property
    def url(self) -> str:
        if self.protocol != 'miai' or type(self.port) is not int:
            raise BotError('Expected a MIAI WebSocket port.')
        ip = ip_address(self.host)
        host = f'[{ip}]' if ip.version == 6 else str(ip)
        return f'ws://{host}:{self.port}/{self.protocol}'


@contextmanager
def transport() -> Iterator[None]:
    try:
        with external_wait():
            yield
    except (OSError, WebSocketException) as error:
        raise BotError('The selected bot connection failed.') from error


def exchange(socket, message: dict) -> dict:
    payload = json.dumps(message, allow_nan = False, separators = (',', ':'))
    with transport():
        socket.send(payload)
        frame = socket.recv()
    if not isinstance(frame, str):
        raise BotError('The bot sent a binary frame.')
    response = json.loads(frame)
    if not isinstance(response, dict):
        raise BotError('The bot must answer with one JSON object.')
    return response


HELLO = dict(type = 'hello', protocol = 'miai', version = 2)


def finite_vector(values, size: int) -> bool:
    return isinstance(values, list) and len(values) == size and all(
        type(value) in (int, float) and math.isfinite(value) for value in values)


def supported_analysis(profile: dict) -> bool:
    items = profile["analysis"]
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        return False
    kinds = [item.get("kind") for item in items]
    return (kinds.count("pt") <= 1 and kinds.count("places") <= 1
            and all(item == {"kind": "pt"} or (item.keys() == {"kind", "points"} and item["kind"] == "places"
                    and finite_vector(item["points"], profile["players"])) for item in items))


def catalog(socket) -> list[dict]:
    answer = exchange(socket, HELLO)
    profiles = answer.pop('profiles')
    if answer != dict(HELLO, type = 'catalog') or type(answer['version']) is not int:
        raise BotError('Expected the MIAI Protocol v2 catalog.')
    for profile in profiles:
        if (profile.keys() != {'model', 'revision', 'players', 'roles', 'policy', 'analysis', 'ahead'}
                or not isinstance(profile['revision'], str) or not profile['revision']
                or not isinstance(profile['model'], str) or not profile['model']
                or type(profile['players']) is not int or not isinstance(profile['roles'], list)):
            raise BotError('Expected a model, revision and capabilities for each profile.')
    return profiles


class Connections:
    """A bot can stop answering without closing its socket. Unblock workers before shutdown drains them."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.stopping = False
        self.active: set[socket.socket] = set()

    @contextmanager
    def connect(self, endpoint: Endpoint) -> Iterator[ClientConnection]:
        url = endpoint.url
        # Preconnect to the selected IP address. A redirect must never change the recipient.
        family = socket.AF_INET6 if ip_address(endpoint.host).version == 6 else socket.AF_INET
        with socket.socket(family, socket.SOCK_STREAM) as raw:
            with self.lock:
                if self.stopping:
                    raise BotError('The viewer is shutting down.')
                self.active.add(raw)
            try:
                session = ExitStack()
                with transport():
                    raw.connect((endpoint.host, endpoint.port))
                    ws = session.enter_context(connect(url, sock = raw, proxy = None, compression = None))
                try:
                    yield ws
                finally:
                    with transport():
                        session.close()
            finally:
                with self.lock:
                    self.active.remove(raw)

    def stop(self) -> None:
        with self.lock:
            self.stopping = True
            for raw in self.active:
                try:
                    raw.shutdown(socket.SHUT_RDWR)
                except OSError:
                    # The peer or WebSocket may have already closed the underlying socket.
                    raw.close()


def discover(endpoint: Endpoint, players: int, connections: Connections, *, roles: set[str]) -> tuple[list[dict], int]:
    """Discover capabilities without sending any seat events."""
    with connections.connect(endpoint) as ws:
        profiles = [p for p in catalog(ws) if p['players'] == players]
    counts = Counter(p['model'] for p in profiles)
    compatible = [p for p in profiles if p['policy'] in ('choice', 'full')
                  and supported_analysis(p) and roles.intersection(p['roles'])]
    available = [p for p in compatible if counts[p['model']] == 1]
    return available, len(compatible) - len(available)


if __name__ == '__main__':
    # The desktop runs this short-lived probe without importing engines or opening the viewer's database.
    request = json.load(sys.stdin)
    endpoint = Endpoint(**request['address'], model = '')
    roles = {'play', 'review'}
    models, duplicates = discover(endpoint, request['players'], Connections(), roles = roles)
    entries = [dict(model = p['model'], roles = [role for role in p['roles'] if role in roles]) for p in models]
    json.dump(dict(models = entries, duplicates = duplicates), sys.stdout)
