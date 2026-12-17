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
"""Mikiri package identity and seat storage geometry, independent of the compiled actor."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from safetensors import safe_open

from riichi_runtime.seats.layout import ByteLayout, SeatLayout, seat_bytes
from .table_rules import TABLES
from .seat_layout import MAX_ACTION_BYTES, MAX_SNAPSHOT_BYTES


@dataclass(frozen = True)
class MikiriModelIdentity:
    artifact_sha256: str
    encoding: str
    precision: str

    def at_pin(self, pin_sha: str) -> MikiriSnapshotIdentity:
        return MikiriSnapshotIdentity(pin_sha, self)


@dataclass(frozen = True)
class MikiriSnapshotIdentity:
    pin_sha: str
    model: MikiriModelIdentity


@dataclass(frozen = True)
class MikiriDescriptor:
    identity: MikiriModelIdentity
    layout: SeatLayout
    players: int
    release: str
    has_outcome: bool

    @property
    def seat_bytes(self):
        return seat_bytes(self.layout)


def mikiri_layout(layers, streams, window, dim, precision, actions):
    history = ByteLayout((layers, 2, streams, window - 1, dim), precision)
    return SeatLayout(history, MAX_SNAPSHOT_BYTES, MAX_ACTION_BYTES, actions * 4)


def describe_mikiri_package(model_path: Path | str) -> MikiriDescriptor:
    """Read admission data without loading a model or materializing tensors."""
    path = Path(model_path)
    with safe_open(path, framework = "numpy") as source:
        manifest = json.loads(source.metadata()["mikiri"])
    players = manifest["riichi"]["players"]
    if (manifest["schema"] != "mikiri_v1" or players not in (3, 4)
            or manifest["game"] != f"riichi_{players}p" or manifest["encoding"] != TABLES[players].encoding):
        raise ValueError("Expected a Riichi 2612 Mikiri package.")
    precision = {"bf16": "bfloat16", "fp32": "float32"}[manifest["matrix_dtype"]]
    actor = manifest["actor"]
    layout = mikiri_layout(actor["layers"], actor["keys"] * actor["temporal_kv_heads"],
                     actor["window"], actor["temporal_head_dim"], precision, actor["actions"])
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return MikiriDescriptor(MikiriModelIdentity(digest, manifest["encoding"], precision),
                            layout, players, manifest["release"], manifest["outcome"] is not None)
