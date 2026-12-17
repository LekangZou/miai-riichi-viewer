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
"""One immutable producer identity for portable frames and pool registration."""

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import re

from riichi_runtime.game.table_rules import TABLES
from miai.server.pin import read_pin

# Release tooling reads this literal without importing the game or the engine.
FRAME_CONTRACT = {
    'format': 'miai_prepared_frames_v4',
    'metadata': 'mahjong_prepared_review_bots_v1',
    'encodings': {'3': 'riichi-3p-2612', '4': 'riichi-4p-2612'},
    'rules': {'3': 'red-fives-kita-no-chi', '4': 'red-fives-chi'},
    'actions': 'ordered-rule-ids-with-policy-indices-and-mjai-events',
    'container': 'npz-utf8-metadata-per-hand-cells-masks-and-separate-ahead-inputs',
    'arrays': {
        '3': {'cells': ['int16', 31, 60], 'masks': ['uint8', 409]},
        '4': {'cells': ['int16', 39, 72], 'masks': ['uint8', 684]},
    },
    'interpretation': 'hand-reset-ahead-after-unplayed-call-open-endings',
}
FRAME_FORMAT = FRAME_CONTRACT['format']
FRAME_DIGEST = hashlib.sha256(json.dumps(FRAME_CONTRACT, sort_keys = True, separators = (',', ':')).encode()).hexdigest()


@dataclass(frozen = True)
class ArtifactIdentity:
    pin: str = field(compare = False)
    format: str
    encoding: str
    digest: str

    def __post_init__(self) -> None:
        if re.fullmatch('[0-9a-f]{40}', self.pin) is None or not self.format or not self.encoding or not re.fullmatch('[0-9a-f]{64}', self.digest):
            raise ValueError('An artifact identity needs its full pin, format and encoding.')

    def fields(self) -> dict:
        return dict(artifact_identity = self.digest, artifact_contract = asdict(self))


def frame_identity(players: int) -> ArtifactIdentity:
    pin = read_pin(Path(__file__).resolve().parents[2] / 'runtime.lock')
    encoding = TABLES[players].encoding
    if encoding != FRAME_CONTRACT['encodings'][str(players)]:
        raise ValueError('The pinned engine and declared frame encodings disagree.')
    return ArtifactIdentity(pin, FRAME_FORMAT, encoding, FRAME_DIGEST)


def frame_contracts() -> dict[int, ArtifactIdentity]:
    return {players: frame_identity(players) for players in TABLES}


def contract_fields(contracts: dict[int, ArtifactIdentity]) -> dict:
    return dict(artifacts = {str(players): contract.fields() for players, contract in contracts.items()})


def pool_identity(identities: dict) -> str:
    """One process serves every variant. Record exactly which identities it holds."""
    return hashlib.sha256(json.dumps(identities, sort_keys = True, separators = (',', ':')).encode()).hexdigest()
