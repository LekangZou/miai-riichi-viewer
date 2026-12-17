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
"""One viewer's information register, separate from belief/world construction."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from riichi_runtime.rules import semantics as rules

@dataclass(frozen = True)
class MahjongInformationSet:
    """A private register and the current hand's redacted MJAI events.

    Events begin at this hand's start_kyoku. Completed hands are not part of
    this field; actor context remains in its separately owned temporal cache.
    """

    state: object
    dora_markers: tuple[int, ...]
    events: tuple[dict, ...]
    opening_state: object

    def __post_init__(self) -> None:
        seat = int(self.state.viewer)
        if not 0 <= seat < 4 or int(self.state.phase) == rules.HAND_END:
            raise ValueError("Belief input must belong to a live viewing seat.")
        for candidate in (self.state, self.opening_state):
            if int(candidate.viewer) != seat or int(candidate.phase) == rules.HAND_END:
                raise ValueError("Belief input must belong to a live viewing seat.")
            players = candidate.game.players
            hands = np.asarray(players.hand_with_red)
            if (hands[seat] < 0).any() or not (np.delete(hands, seat, axis = 0) == -1).all():
                raise ValueError("Belief input must retain only the viewer's concealed hand.")
            if not (np.asarray(candidate.game.round_state.deck) == -1).all():
                raise ValueError("An information set cannot contain a concrete wall.")
            if not (np.asarray(candidate.game.round_state.ura_dora_indicators) == -1).all():
                raise ValueError("An information set cannot contain concrete ura dora indicators.")
            for name, values in (
                ("can_win", players.can_win),
                ("furiten_by_discard", players.furiten_by_discard),
                ("furiten_by_pass", players.furiten_by_pass),
                ("legal_action_mask", players.legal_action_mask),
                ("has_yaku", players.has_yaku),
                ("passed", candidate.passed),
                ("host_tracker.passed", candidate.host_tracker.passed),
            ):
                if np.delete(np.asarray(values), seat, axis = 0).any():
                    raise ValueError(f"An information set cannot disclose another seat's private {name}.")
        for field in ("phase", "focus", "claim_tile", "turn_kind"):
            if int(getattr(self.opening_state, field)) != int(getattr(self.state, field)):
                raise ValueError(f"Opening state contradicts live {field}.")
        if (int(self.state.focus) == seat
                and int(self.opening_state.game.round_state.last_draw) != int(self.state.game.round_state.last_draw)):
            raise ValueError("Opening state contradicts live last_draw.")
        if not 1 <= len(self.dora_markers) <= 5:
            raise ValueError("An information set needs its public dora markers.")
        for event in self.events:
            if event["type"] == "start_kyoku" and any(
                any(tile != "?" for tile in hand) for owner, hand in enumerate(event["tehais"]) if owner != seat
            ):
                raise ValueError("An information-set trace cannot disclose another concealed deal.")
            if event["type"] == "tsumo" and event["actor"] != seat and event["pai"] != "?":
                raise ValueError("An information-set trace cannot disclose another private draw.")
