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
from miai.server.protocol import identity_for

def play_the_hand(client, code: str, token: str) -> list[dict]:
    """The player's side of a single hand over the socket, to the game's end: each decision's first option, and one
    move for an older decision first. Every message is a declared one."""

    received = []
    with client.websocket_connect(f"/ws/rooms/{code}") as socket:
        socket.send_json(dict(type = "hello", player_token = token, protocol = identity_for("riichi")))
        answered: set[int] = set()
        stale = True
        while True:
            message = socket.receive_json()
            received.append(message)
            if message["type"] == "error":
                assert message["code"] == "move_stale" and message["decision_key"] == "-1", message
                continue
            view = message["view"]
            if view["over"]:
                return received
            if view["turn"] in answered or not (view["waiting"] or view["options"]):
                continue
            answered.add(view["turn"])
            if stale:
                stale = False
                socket.send_json(dict(type = "action", submission = message["submission"], action = dict(pick = 0), decision_key = "-1"))
            move = dict(next = True) if view["waiting"] else dict(pick = 0)
            socket.send_json(dict(type = "action", submission = message["submission"], action = move, decision_key = str(view["turn"])))
