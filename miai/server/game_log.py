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
"""Serialized append-only game journals shared by overlapping table workers."""

from __future__ import annotations

import os
from pathlib import Path

from miai.server.file_io import file_lock as lock_descriptor


def append_line(path: Path, line: str) -> None:
    """Do not report success to the table until the complete line reaches disk."""
    with path.open("a", encoding = "utf-8") as file:
        lock_descriptor(file.fileno())
        file.write(line)
        file.flush()
        os.fsync(file.fileno())


def read_lines(path: Path) -> list[str]:
    with path.open("r", encoding = "utf-8") as file:
        lock_descriptor(file.fileno(), shared = True)
        return file.read().splitlines()
