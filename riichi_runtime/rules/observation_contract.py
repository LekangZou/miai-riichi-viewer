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
"""Field identities and view maps, shared by device and host projections."""

import numpy as np
from riichi_runtime.fields import slot_offsets
from riichi_runtime.rules import semantics as rules
from riichi_runtime.rules.spec import TOKEN_MAX, REWARD_FIELDS

REWARD_SLOT_SIZES = (TOKEN_MAX,) * REWARD_FIELDS
HOST = "host"
HOST_NUM_KEYS = 39
HOST_ROW_TYPE = np.arange(34,dtype = np.int32)
HOST_TILE_SLOT_SIZES = ((9,) * 4 + (2,) * 4 + (18,) * 44 + (4,) * 4 + (11,) * 16
                      + (9,) * 8 + (2,) * 8 + (9,) * 4 + (3, 3, 9, 9, 5, 3))
HOST_SEAT_SLOT_SIZES = ((4, 4, 2) + (16,) * 4 + (4, 3, 2, 2, 5, 5, 9, 2)
                      + (9, 2, 2, 6, 24, 2) + (16,) * 9 + (18,) * 16
                      + (4, 2) + REWARD_SLOT_SIZES + (3,))
HOST_REGISTER_SLOT_SIZES = (
    4,
    4,
    16,
    16,
    18,
    4,
    rules.NUM_PHASES,
    4,
    rules.NUM_TURN_KINDS,
    2,
    5,
    2,
    2,
    rules.NUM_END_KINDS
)
HOST_TILE_FIELDS = {
    "hand": slice(0, 4), "passed": slice(4, 8), "structure": slice(8, 52),
    "furiten": slice(52, 56), "melds": slice(56, 72), "tedashi": slice(72, 76),
    "tsumogiri": slice(76, 80), "after_riichi": slice(80, 84), "since_discard": slice(84, 88),
    "revealed": slice(88, 92), "drawn": 92, "claimable": 93, "unseen": 94,
    "not_public": 95, "dora": 96, "won": 97,
}
HOST_TILE_FIELDS["riichi_discard"] = slice(len(HOST_TILE_SLOT_SIZES), len(HOST_TILE_SLOT_SIZES) + 4)
HOST_TILE_SLOT_SIZES += (3,) * 4
HOST_SEAT_FIELDS = {
    "absolute_seat": 0, "wind": 1, "dealer": 2, "score": slice(3, 7), "place": 7,
    "riichi": 8, "ippatsu": 9, "closed": 10, "meld_count": 11, "kan_count": 12,
    "discard_count": 13, "size_kind": 14, "meld_suit": 15, "meld_simples": 16,
    "meld_pungs": 17, "meld_yakuhai": 18, "meld_dora": 19, "nagashi": 20,
    "reversal": slice(21, 30), "yaku": slice(30, 46), "furiten": 46,
    "riichi_possible": 47, "reward": slice(48, 52), "reveal": 52,
}
HOST_TILE_FIELDS["called_away"] = slice(len(HOST_TILE_SLOT_SIZES), len(HOST_TILE_SLOT_SIZES) + 4)
HOST_TILE_SLOT_SIZES += (9,) * 4
HOST_NUM_SLOTS = max(len(HOST_TILE_SLOT_SIZES), len(HOST_SEAT_SLOT_SIZES), len(HOST_REGISTER_SLOT_SIZES))
HOST_FIELD_SIZES = HOST_TILE_SLOT_SIZES + HOST_SEAT_SLOT_SIZES + HOST_REGISTER_SLOT_SIZES


_HOST_SOURCE_SHAPES = (
    ("called_away", (4, 34)),
    ("hand", (4, 34)), ("passed", (4, 34)), ("structure", (4, 34, 11)), ("furiten", (4, 34)),
    ("melds", (4, 4, 34)), ("tedashi", (4, 34)), ("tsumogiri", (4, 34)),
    ("after_riichi", (4, 34)), ("since_discard", (4, 34)), ("revealed", (4, 34)),
    ("drawn", (5, 34)), ("claimable", (34,)), ("unseen", (5, 34)),
    ("not_public", (34,)), ("multiplier", (34,)), ("won", (34,)),
    ("absolute_seat", (4,)), ("wind", (4,)), ("dealer", (4,)), ("score", (4, 4)),
    ("place", (4,)), ("riichi", (4,)), ("ippatsu", (4,)), ("closed", (4,)),
    ("meld_count", (4,)), ("kan_count", (4,)), ("discard_count", (4,)), ("size_kind", (4,)),
    ("meld_cues", (4, 6)), ("reversal", (4, 9)), ("yaku", (4, 16)),
    ("furiten_kind", (4,)), ("riichi_possible", (4,)), ("reward", (4, 4)),
    ("reveal", (4,)), ("register", (len(HOST_REGISTER_SLOT_SIZES),)), ("focus", (5,)),
    ("riichi_discard", (4, 34)),
)


def _build_host_projection_indices():
    sources, offset = {}, 1
    for name, shape in _HOST_SOURCE_SHAPES:
        size = int(np.prod(shape))
        sources[name] = np.arange(offset, offset + size, dtype = np.int32).reshape(shape)
        offset += size
    indices = np.zeros((5, HOST_NUM_KEYS, HOST_NUM_SLOTS), dtype = np.int32)
    for view in range(5):
        seats = (view + np.arange(4)) % 4 if view < 4 else np.arange(4)
        visible = np.arange(4) == 0 if view < 4 else np.ones(4, dtype = bool)
        for name, field in HOST_TILE_FIELDS.items():
            if not isinstance(field, slice):
                continue
            values = sources[name][seats]
            if name in ("hand", "passed", "structure", "furiten"):
                values = np.where(visible.reshape((4,) + (1,) * (values.ndim - 1)), values, 0)
            values = np.moveaxis(values, -1 if name == "melds" else 1, 0).reshape(34, -1)
            indices[view, :34, HOST_TILE_FIELDS[name]] = values
        for name in ("drawn", "claimable", "unseen", "not_public", "dora", "won"):
            values = sources["multiplier" if name == "dora" else name]
            indices[view, :34, HOST_TILE_FIELDS[name]] = values[view] if name in ("drawn", "unseen") else values
        for name, field in HOST_SEAT_FIELDS.items():
            if name.startswith("meld_") and name not in ("meld_count",):
                continue
            if name == "nagashi":
                continue
            values = sources["furiten_kind" if name == "furiten" else name][seats]
            if name in ("yaku", "furiten", "riichi_possible", "reward"):
                values = np.where(visible.reshape((4,) + (1,) * (values.ndim - 1)), values, 0)
            indices[view, 34:38, field] = values
        indices[view, 34:38, 15:21] = sources["meld_cues"][seats]
        indices[view, 38, :len(HOST_REGISTER_SLOT_SIZES)] = sources["register"]
        indices[view, 38, 7] = sources["focus"][view]
    offsets = np.zeros((HOST_NUM_KEYS, HOST_NUM_SLOTS), dtype = np.int32)
    all_offsets = np.asarray(slot_offsets(HOST_FIELD_SIZES))
    tile_end = len(HOST_TILE_SLOT_SIZES)
    seat_end = tile_end + len(HOST_SEAT_SLOT_SIZES)
    offsets[:34] = all_offsets[:tile_end]
    offsets[34:38, :len(HOST_SEAT_SLOT_SIZES)] = all_offsets[tile_end:seat_end]
    offsets[38, :len(HOST_REGISTER_SLOT_SIZES)] = all_offsets[seat_end:]
    return indices, offsets


_HOST_PROJECTION_INDICES, _HOST_PROJECTION_OFFSETS = _build_host_projection_indices()
