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
"""The typed Mahjong wire bounds recorded in each compiled bundle."""

from riichi_runtime.seats.format import encoded
from riichi_runtime.seats.layout import ByteLayout, SeatLayout
from .mjai_tiles import TILE_NAMES
from riichi_runtime.mahjax.red_mahjong.action import Action
from riichi_runtime.rules.action_contract import NUM_ACTIONS

MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024
# A structural upper bound: every reaction field at its native maximum width.
# Some variants omit fields; reserving the complete field shape is intentional.
_LONGEST_TILE = max(TILE_NAMES, key = len)
_INDEX = None if len(encoded(None)) >= len(encoded(Action.NUM_ACTION - 1)) else Action.NUM_ACTION - 1
MAX_ACTION_BYTES = len(encoded(dict(event = dict(type = "daiminkan", actor = 3, target = 3,
    pai = _LONGEST_TILE, consumed = [_LONGEST_TILE] * 4, tsumogiri = False),
    native_action = _INDEX, riichi_discard = _INDEX)))


def seat_layout(geometry) -> SeatLayout:
    return SeatLayout(ByteLayout((geometry.layers, 2, geometry.streams, geometry.window - 1,
                                 geometry.temporal_head_dim), "bfloat16"), MAX_SNAPSHOT_BYTES, MAX_ACTION_BYTES, NUM_ACTIONS * 4)
