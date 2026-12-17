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
"""File revisions reused by the match dashboards and projected request statistics."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Generic, Hashable, TypeVar

T = TypeVar("T")


class FileCache(Generic[T]):
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[Hashable, tuple[tuple, T]] = {}

    def read(self, path: Path, load: Callable[[], T], *, revision: tuple = ()) -> T:
        stat = path.stat()
        key = (stat.st_size, stat.st_mtime_ns, revision)
        return self.read_revision(path, load, revision = key)

    def read_revision(self, key: Hashable, load: Callable[[], T], *, revision: tuple) -> T:
        """Reuse one value until its caller's explicit source revision changes."""

        with self._lock:
            known = self._entries.get(key)
            if known is not None and known[0] == revision:
                return known[1]
            value = load()
            self._entries[key] = revision, value
            return value

    def retain(self, paths: set[Path]) -> None:
        with self._lock:
            self._entries = {path: value for path, value in self._entries.items() if path in paths}
