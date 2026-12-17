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
"""Event-time counters for the health sampler's aligned five-minute slots."""

from collections import Counter
import threading

SLOT_SECONDS = 300
KEEP_SECONDS = 24 * 3600


class SlotCounters:
    def __init__(self) -> None:
        self.buckets: dict[int, Counter] = {}
        self.lock = threading.Lock()

    def note(self, key: str, *, at: float, count: int = 1) -> None:
        start = int(at // SLOT_SECONDS) * SLOT_SECONDS
        with self.lock:
            self.buckets = {slot: values for slot, values in self.buckets.items() if slot >= start - KEEP_SECONDS}
            self.buckets.setdefault(start, Counter())[key] += count

    def snapshot(self) -> dict[str, dict[str, int]]:
        with self.lock:
            return {str(slot): dict(values) for slot, values in self.buckets.items()}
