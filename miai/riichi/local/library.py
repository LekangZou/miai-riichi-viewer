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
"""The desktop library's games as the list shows them, read as the review reads a log (``read_tenhou6``): for each
kept log its players' names by the log's seats and the scores its game ends on (None when the log does
not say how it ended); None for a log the review cannot read, which the library leaves out."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from riichi_runtime.game.tenhou6 import TenhouLogError, read_tenhou6


def entry(path: Path) -> dict | None:
    try:
        game = read_tenhou6(json.loads(path.read_text(encoding = "utf-8")))
    except (TenhouLogError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return dict(names = list(game.names), scores = game.events[-1].get("scores"))


if __name__ == "__main__":
    # The desktop runs this short-lived reader on the logs it has not read yet, named by paths it chose itself.
    json.dump([entry(Path(path)) for path in json.load(sys.stdin)], sys.stdout, ensure_ascii = False)
