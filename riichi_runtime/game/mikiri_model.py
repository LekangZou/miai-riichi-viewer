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
"""Native Mikiri execution for play, review and simulation."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
from mikiri import MikiriLibrary, MikiriModelHandle

from riichi_runtime.outcome_types import MahjongOutcomeSequence, MahjongPolicySequence
from . import mikiri_descriptor
from .mjai_events import private
from .mjai_tiles import rules_action


class MikiriModel:
    """One native model shared by workers that borrow independent seat histories."""

    def __init__(self, library: MikiriLibrary, handle: MikiriModelHandle, descriptor: mikiri_descriptor.MikiriDescriptor, *,
                 with_outcome: bool):
        self.library = library
        self.with_outcome = with_outcome
        self.handle = handle
        self.info = info = handle.info
        self.identity = descriptor.identity
        self.artifact_sha256 = self.identity.artifact_sha256
        self.layout = descriptor.layout
        self.players = descriptor.players
        self.seat_bytes = descriptor.seat_bytes
        self.name = f"Mikiri {descriptor.release} ({self.artifact_sha256[:12]})"
        layout = mikiri_descriptor.mikiri_layout(info.layers, info.keys * info.temporal_kv_heads, info.window,
                         info.temporal_head_dim, "bfloat16" if info.is_bf16 else "float32", info.actions)
        if (info.model_sha256.hex() != self.artifact_sha256 or info.players != self.players
                or info.has_outcome != descriptor.has_outcome or self.layout != layout):
            raise ValueError("Loaded Mikiri model differs from the seat descriptor.")

    @classmethod
    def load(cls, model_path: Path | str, *, library: MikiriLibrary, with_outcome: bool | Literal["available"]) -> MikiriModel:
        descriptor = mikiri_descriptor.describe_mikiri_package(model_path)
        if with_outcome == "available":
            with_outcome = descriptor.has_outcome
        if with_outcome and not descriptor.has_outcome:
            raise ValueError("Review requires a Mikiri package with an outcome decoder.")
        handle = library.load_file(model_path)
        try:
            return cls(library, handle, descriptor, with_outcome = with_outcome)
        except BaseException:
            handle.close()
            raise

    def review_rows(self, cells, masks, ahead):
        """Advance one hand. Probe only the selected unplayed calls at their real prefix."""
        if self.with_outcome:
            support = np.linspace(*self.info.value_support, self.info.value_bins)

        def read(forward, observations, legal):
            out = forward(ring, observations, legal, with_outcome = self.with_outcome)
            if not self.with_outcome:
                return MahjongPolicySequence(out.logits)
            return MahjongOutcomeSequence(out.logits, out.outcome_action_probs, out.outcome_tile_danger,
                                          out.outcome_value_probs @ support, out.outcome_temperature)

        ring = self.handle.new_ring()
        pieces, taken = [], {}
        start = 0
        try:
            for last in sorted({*ahead, len(cells) - 1}):
                piece = read(self.handle.advance, cells[start:last + 1], masks[start:last + 1])
                pieces.append(piece)
                start = last + 1
                if last in ahead:
                    lead = ahead[last].chosen(piece.logits[-1])
                    if lead is not None:
                        branch, mask = ahead[last].rows[lead]
                        probe = read(self.handle.probe, branch[None], mask[None])
                        taken[last] = lead, type(probe)(*(field[0] for field in probe))
        finally:
            ring.close()
        return type(pieces[0])(*(np.concatenate(column) for column in zip(*pieces, strict = True))), taken

    def simulation_seat(self, *, seat, east, bot):
        session = self.handle.new_mjai_session(
            seat = seat, east_only = east, bot = bot, top_k = self.info.actions)
        return SimulationSeat(session, seat)

    def close(self) -> None:
        self.handle.close()


class SimulationSeat:
    """A branch's private actor stream. The authoritative table owns play."""

    def __init__(self, session, seat):
        self.session = session
        self.seat = seat
        self.pending = []

    def feed(self, events):
        self.pending.extend(private(event, self.seat) for event in events)

    def choose(self, *, declaring: bool) -> int:
        result = self.session.feed(self.pending, with_outcome = False)
        self.pending.clear()
        if not result["acted"]:
            raise RuntimeError("Mikiri has no decision for the active simulation seat.")
        reply = result["reply"]
        if declaring and result["top_k"]:
            # A branch can start after a recorded declaration, before its discard.
            chosen = next(row["mjai"] for row in result["top_k"] if row["mjai"]["type"] == "reach_dahai")
            reply = dict(chosen, type = "dahai")
        return int(rules_action(reply))

    def close(self):
        self.session.close()
