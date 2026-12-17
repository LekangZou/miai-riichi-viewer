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
"""Stable seat and decision identities shared by the games."""

import hashlib
import json


def seat_request_id(seat_id: str, operation_key: int | dict) -> str:
    if type(seat_id) is not str or not seat_id or type(operation_key) not in (int, dict):
        raise ValueError("A seat request needs its server-owned ID and operation identity.")
    encoded = json.dumps(
        [seat_id, operation_key],
        sort_keys = True,
        ensure_ascii = False,
        allow_nan = False,
        separators = (",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()[:32]


def action_request_id(record_id: str) -> str:
    return hashlib.sha256(record_id.encode()).hexdigest()[:32]


def player_seat_id(player: str) -> str:
    if type(player) is not str or not player:
        raise ValueError("A seat player key must be a non-empty string.")
    return hashlib.sha256(f"player:{player}".encode()).hexdigest()[:32]


def table_seat_id(session_id: int, seat_tag: str) -> str:
    return hashlib.sha256(f"table:{int(session_id)}:{seat_tag}".encode()).hexdigest()[:32]
