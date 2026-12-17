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
"""Fixed records and seat views for the Action documentation and serving warm-up."""

FIRST_DISCARD = [
    {"type": "start_game", "id": 0, "aka_flag": True, "num_players": 4},
    {
        "type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 0, "dora_marker": "9p",
        "scores": [25000, 25000, 25000, 25000],
        "tehais": [
            ["1m", "2m", "3m", "5m", "7m", "6p", "7p", "8p", "1s", "4s", "8s", "S", "N"],
            ["?"] * 13, ["?"] * 13, ["?"] * 13,
        ],
    },
    {"type": "tsumo", "actor": 0, "pai": "C"},
]


def sanma_record() -> dict:
    """A three-player South hand with a North extraction and a replacement-tile win."""
    return dict(name = ["A", "B", "C", ""], rule = dict(disp = "三南喰赤", aka = 1), log = [[
        [4, 0, 0], [35000, 35000, 35000, 0], [43], [],
        [21, 22, 23, 24, 25, 26, 31, 32, 33, 37, 38, 39, 45], [44, 45], ["f44"],
        [11, 11, 19, 19, 21, 22, 23, 24, 25, 26, 27, 28, 29], [], [],
        [31, 32, 33, 34, 35, 36, 37, 38, 39, 41, 41, 42, 42], [], [],
        [], [], [], ["和了", [7800, -3900, -3900, 0], [0, 0, 0, "30符4飜3900点∀", "門前清自摸和(1飜)", "嶺上開花(1飜)", "ドラ(2飜)"]]
    ]])


def sanma_opening() -> list[dict]:
    """Seat zero at its first decision, holding the North it can extract."""
    from riichi_runtime.game.mjai_events import private
    from riichi_runtime.game.tenhou6 import read_tenhou6

    events = read_tenhou6(sanma_record()).events
    return [private(event, 0) for event in events[:3]]
