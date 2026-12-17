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
"""Native hand completion and distance calculations."""

import ctypes
import functools
from pathlib import Path
from riichi_runtime.native_files import DISTANCE

import numpy as np

from riichi_runtime.rules.tables import load_restricted_tables, load_rule_cache, load_suit_tables, load_yaku_tables


@functools.cache


def _load_kernel():
    kernel = ctypes.CDLL(str(Path(__file__).with_name(DISTANCE)))
    kernel.MahjongPrivateObservationHost.restype = ctypes.c_char_p
    kernel.MahjongPrivateObservationHost.argtypes = (
        [ctypes.c_void_p] * 2 + [ctypes.c_int] * 3 + [ctypes.c_void_p] * 17
    )
    kernel.MahjongWaitsHost.restype = ctypes.c_uint64
    kernel.MahjongWaitsHost.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    return kernel


@functools.cache


def _tables():
    yaku = load_yaku_tables()
    arrays = (*load_suit_tables(), *load_restricted_tables(), *(yaku[name] for name in (
        "suits", "pungs", "choose", "blocked_duplicate", "blocked_offsets", "blocked_powers", "gates",
    )), np.asarray(load_rule_cache("hand"), dtype = np.uint32))
    return tuple(np.ascontiguousarray(value) for value in arrays)


def private_observation_values(hand, melds, count: int, wind: int, round_wind: int):
    """One known hand -> 390 categories, 35 wait-word pairs and uncapped costs."""
    hand = np.ascontiguousarray(hand, dtype = np.int32)
    melds = np.ascontiguousarray(melds, dtype = np.uint16)
    if hand.shape != (34,) or melds.shape != (4,):
        raise ValueError("Mahjong private features require 34 counts and four melds.")
    cache, waits = np.empty(390, np.int8), np.empty((35, 2), np.uint32)
    yaku, families = np.empty(5, np.int32), np.empty(10, np.int32)
    operands = (*_tables(), cache, waits, yaku, families)
    error = _load_kernel().MahjongPrivateObservationHost(
        hand.ctypes.data, melds.ctypes.data, count, wind, round_wind,
        *(value.ctypes.data for value in operands),
    )
    if error is not None:
        raise ValueError(error.decode())
    return cache, waits, yaku, families


def waits(hand) -> np.ndarray:
    """The exact Mahjax completion mask, with no fifth-copy waits."""
    hand = np.ascontiguousarray(hand, dtype = np.int32)
    if hand.shape != (34,) or ((hand < 0) | (hand > 4)).any():
        raise ValueError("Mahjong waits require 34 known counts in 0..4.")
    table = np.asarray(load_rule_cache("hand"), dtype = np.uint32)
    bits = _load_kernel().MahjongWaitsHost(hand.ctypes.data, table.ctypes.data)
    return ((np.uint64(bits) >> np.arange(34, dtype = np.uint64)) & 1).astype(bool)
