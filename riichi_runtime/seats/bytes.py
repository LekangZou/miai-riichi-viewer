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
"""Aligned byte owners for disposable history; no undo or pre-images."""

import ctypes

import numpy as np

from .layout import ByteLayout


class HistoryBytes:
    def __init__(self, layout: ByteLayout, region):
        self.layout, self.region = layout, region
        self.array = np.frombuffer(region, dtype = layout.dtype, count = int(np.prod(layout.shape))).reshape(layout.shape)
        self.position = 0

    def claim(self, slot):
        if not 0 <= slot < self.layout.shape[3]:
            raise ValueError("History slot is outside its layout.")
        return slot

    def reset(self):
        self.position = 0


def aligned_region(size: int):
    owner = bytearray(size + 63)
    offset = (-ctypes.addressof(ctypes.c_char.from_buffer(owner))) % 64
    return memoryview(owner)[offset:offset + size]


class MemoryBytes(HistoryBytes):
    def __init__(self, layout: ByteLayout):
        super().__init__(layout, aligned_region(max(layout.dtype.itemsize, layout.nbytes)))
