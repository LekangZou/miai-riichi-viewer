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
"""Immutable NumPy rule tables shared by host inference and device adapters."""

import functools
import importlib.resources as resources
from pathlib import Path

import numpy as np


@functools.cache


def load_rule_cache(name: str) -> np.ndarray:
    if name not in ("hand", "shanten", "yaku"):
        raise ValueError(f"Unknown Mahjong rule cache {name!r}.")
    path = resources.files("riichi_runtime.mahjax._src.cache").joinpath(f"{name}_cache.npz")
    with np.load(path, allow_pickle = False) as archive:
        result = archive["data"]
    result.flags.writeable = False
    return result


@functools.cache


def load_suit_tables() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pack the existing Mahjax marginal table into the kernel's native words."""
    rows = load_rule_cache("shanten").reshape(-1, 9)
    without = np.cumsum(rows[:, :4], axis = -1, dtype = np.uint32)
    paired = np.concatenate(
        (rows[:, 4:5], rows[:, 4:5] + np.cumsum(rows[:, 5:], axis = -1, dtype = np.uint32)),
        axis = -1
    )
    without = np.sum(without << (4 * np.arange(4, dtype = np.uint32)), axis = -1, dtype = np.uint32).astype(np.uint16)
    paired = np.sum(paired << (4 * np.arange(5, dtype = np.uint32)), axis = -1, dtype = np.uint32)
    forced = (rows[:, 4] | (rows[:, 0] << 2) | ((rows[:, 4] + rows[:, 5]) << 4)).astype(np.uint8)
    return without, paired, forced


@functools.cache


def load_restricted_tables() -> tuple[np.ndarray, np.ndarray]:
    with np.load(Path(__file__).with_name("distance_tables.npz"), allow_pickle = False) as archive:
        return tuple(np.ascontiguousarray(archive[name].transpose(2, 0, 1), dtype = np.int8)
                     for name in ("tanyao", "outside"))


@functools.cache


def load_yaku_tables() -> dict[str, np.ndarray]:
    with np.load(Path(__file__).with_name("yaku_tables.npz"), allow_pickle = False) as archive:
        tables = {name: archive[name] for name in archive.files}
    for value in tables.values():
        value.flags.writeable = False
    return tables
