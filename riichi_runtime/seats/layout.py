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
"""Physical byte geometry, independent of an inference framework."""

from dataclasses import dataclass
import math

import numpy as np

ELEMENTS = {"bfloat16": np.dtype("<u2"), "float32": np.dtype("<u4")}


@dataclass(frozen = True)
class ByteLayout:
    shape: tuple[int, int, int, int, int]
    element: str

    def __post_init__(self):
        if len(self.shape) != 5 or self.shape[1] != 2 or any(type(n) is not int or n < 0 for n in self.shape):
            raise ValueError("History requires [layers, 2, streams, slots, head width].")
        if any(self.shape[i] == 0 for i in (0, 2, 4)) or self.element not in ELEMENTS:
            raise ValueError("Invalid history geometry or element type.")

    @property
    def dtype(self):
        return ELEMENTS[self.element]

    @property
    def nbytes(self):
        return math.prod(self.shape) * self.dtype.itemsize

    @property
    def slot_shape(self):
        return self.shape[:3] + self.shape[4:]

    @property
    def slot_bytes(self):
        return math.prod(self.slot_shape) * self.dtype.itemsize


@dataclass(frozen = True)
class StateBounds:
    snapshot_bytes: int
    action_bytes: int

    def __post_init__(self):
        if type(self.snapshot_bytes) is not int or self.snapshot_bytes < 1 or type(self.action_bytes) is not int or self.action_bytes < 4:
            raise ValueError("Seat regions require explicit snapshot and JSON-action bounds.")


@dataclass(frozen = True)
class CacheLayout:
    history: ByteLayout
    logits_bytes: int

    def __post_init__(self):
        if type(self.logits_bytes) is not int or self.logits_bytes < 1:
            raise ValueError("The cache requires an explicit boundary-logit byte length.")


@dataclass(frozen = True)
class SeatLayout:
    """Bundle sizing for independent authority bounds and optional cache geometry."""

    history: ByteLayout
    snapshot_bytes: int
    action_bytes: int
    logits_bytes: int

    def __post_init__(self):
        self.bounds
        self.cache

    @property
    def bounds(self):
        return StateBounds(self.snapshot_bytes, self.action_bytes)

    @property
    def cache(self):
        return CacheLayout(self.history, self.logits_bytes)


def bounds_data(bounds):
    return dict(snapshot_bytes = bounds.snapshot_bytes, action_bytes = bounds.action_bytes)


def read_bounds(value):
    if type(value) is not dict or set(value) != {"snapshot_bytes", "action_bytes"}:
        raise ValueError("State bounds require explicit snapshot/action regions.")
    return StateBounds(**value)


def cache_layout_data(layout):
    return dict(history = dict(shape = list(layout.history.shape), element = layout.history.element),
                logits_bytes = layout.logits_bytes)


def read_cache_layout(value):
    if type(value) is not dict or set(value) != {"history", "logits_bytes"}:
        raise ValueError("A cache layout requires history and boundary logits.")
    history = value["history"]
    if type(history) is not dict or set(history) != {"shape", "element"} or type(history["shape"]) is not list:
        raise ValueError("A cache layout requires explicit physical history geometry.")
    return CacheLayout(ByteLayout(tuple(history["shape"]), history["element"]), value["logits_bytes"])


def layout_data(layout: SeatLayout) -> dict:
    return dict(history = dict(shape = list(layout.history.shape), element = layout.history.element),
                snapshot_bytes = layout.snapshot_bytes, action_bytes = layout.action_bytes, logits_bytes = layout.logits_bytes)


def read_layout(value) -> SeatLayout:
    if type(value) is not dict or set(value) != {"history", "snapshot_bytes", "action_bytes", "logits_bytes"}:
        raise ValueError("A seat layout requires every typed storage region.")
    history = value["history"]
    if type(history) is not dict or set(history) != {"shape", "element"} or type(history["shape"]) is not list:
        raise ValueError("A seat layout requires explicit physical history geometry.")
    return SeatLayout(ByteLayout(tuple(history["shape"]), history["element"]), value["snapshot_bytes"], value["action_bytes"], value["logits_bytes"])


def head_bytes(bounds: StateBounds) -> int:
    from sys import float_info
    from .format import UINT64_MAX, RECENT_REQUESTS, encoded, envelope

    ids = [f"{number:032x}" for number in range(1, RECENT_REQUESTS + 1)]
    answer = dict(request_id = ids[-1], digest = "f" * 64, action = None, timed_out = False)
    head = dict(schema = 1, seat_id = "f" * 32, incarnation = UINT64_MAX, generation = UINT64_MAX,
                bounds = bounds_data(bounds), image = 1,
                snapshot_sha256 = "f" * 64, answer = answer, recent_ids = ids, last_used = float_info.max)
    return len(envelope(head)) - len(encoded(None)) + bounds.action_bytes


@dataclass(frozen = True)
class SeatBytes:
    """Separate maximum logical authority and optional-cache file bytes."""

    state_bytes: int
    cache_bytes: int


def cache_head_bytes(layout: CacheLayout) -> int:
    from .format import UINT64_MAX, envelope
    return len(envelope(dict(schema = 1, layout = cache_layout_data(layout), key = "f" * 64, event_count = UINT64_MAX,
                             position = UINT64_MAX, logits_sha256 = "f" * 64)))


def seat_bytes(layout: SeatLayout) -> SeatBytes:
    """Maximum regular-file reservations; filesystem blocks/inodes are separate."""
    from .format import UINT64_MAX, envelope
    state = len(envelope(dict(incarnation = UINT64_MAX))) + 2 * (8 + layout.snapshot_bytes) + 2 * (8 + head_bytes(layout.bounds))
    cache = max(layout.history.dtype.itemsize, layout.history.nbytes) + 8 + layout.logits_bytes + 2 * (8 + cache_head_bytes(layout.cache))
    return SeatBytes(state, cache)
