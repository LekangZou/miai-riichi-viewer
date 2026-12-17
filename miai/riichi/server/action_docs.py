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
"""The Riichi action API's public documentation and its example."""

from miai.riichi.action_examples import FIRST_DISCARD, sanma_opening

EXAMPLE_INPUTS = {
    "first_discard": {"events": FIRST_DISCARD, "mode": "balanced", "east": False},
    "north_draw": {"events": sanma_opening(), "mode": "avoid_third", "east": False},
}

ACTION_API_DESCRIPTION = """
Take a player, then submit `POST /api/act/batch` with `{"queries": [{"player": "...", "input": {...}}, ...]}`, each input what
has happened since that player's last one, in MJAI form. The response is `{"answers": [{"player": "...", "action": {...}}, ...]}`:
each player's next reaction, from the model serving this site. In this game the note below about sending the same input
again does not hold: an input's events are added to the player's game each time it is sent. Send each input once; after a
lost response, start a new game.

| Input field | Meaning |
| --- | --- |
| `events` | The events since this player's last input, starting with `start_game`. Set `num_players` to 3 or 4, `aka_flag` to `true`, and `id` to your seat number, starting at 0. Use `"?"` for other seats’ hands and draws |
| `mode` | Choose `first` or `balanced` in either game, `avoid_third` in three-player games or `avoid_fourth` (C) or `human` (experimental H) in four-player games. Set this at `start_game` |
| `east` | `true` for an East-only game, read at `start_game` |

Memory starts afresh at each `start_kyoku`. Keep sending the ordered event stream
across hand boundaries.

Both games use red fives. In three-player games there is no chi. A North extraction is
`{"type": "kita", "actor": 0, "pai": "N"}`. Send the extraction and the replacement draw in order.

An action is one MJAI event, such as
`{"type": "dahai", "actor": 0, "pai": "C", "tsumogiri": true}`, and `{"type": "none"}` when the seat has nothing to do. A
riichi answer names its discard in `pai` and `tsumogiri`; send the `reach` event, and the discard after it comes as the next
answer. Actions are model decisions, not fixed responses promised by the API.

`POST /api/act/options` takes the same body with exactly one query and answers it in the same form at once, without the
batch's 10 seconds; it answers one query every 2 seconds from an address, and one sent sooner receives HTTP 429 with
`Retry-After`. Its action carries `meta`, what the model chose among. A player may be asked at either entry.

| `meta` field | Meaning |
| --- | --- |
| `options` | Every legal reaction as `{"action": {...}, "p": 0.62}`, likeliest first: the MJAI event it would be and the model's probability for it. The probabilities add up to 1 and the first is the answer. Discarding the drawn tile and discarding a copy of it from the hand are two options. Empty when the seat has nothing to do |
| `riichi_discards` | Where the answer is a riichi, the discards its `pai` was chosen among, in the same form: what `options` will hold after the `reach` event. Empty otherwise |
"""

__all__ = ["ACTION_API_DESCRIPTION", "EXAMPLE_INPUTS"]
