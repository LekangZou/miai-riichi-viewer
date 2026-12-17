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
"""The desktop library's reader, run as the desktop runs it."""

import json
from pathlib import Path
import subprocess
import sys

from miai.riichi.worker.warmup import SAMPLES


def test_the_reader_gives_each_log_its_names_and_final_scores_in_the_order_asked(tmp_path: Path):
    unreadable = tmp_path / "unreadable.json"
    unreadable.write_text(json.dumps({"name": ["A", "B", "C", "D"], "log": []}))
    truncated = tmp_path / "truncated.json"
    truncated.write_bytes(b'{"log":')
    invalid = tmp_path / "invalid.json"
    invalid.write_bytes(b'\xff')
    sanma, yonma = SAMPLES
    paths = [str(yonma), str(unreadable), str(truncated), str(invalid), str(sanma)]
    done = subprocess.run([sys.executable, "-m", "miai.riichi.local.library"], input = json.dumps(paths),
                          capture_output = True, text = True, check = True, cwd = Path(__file__).parents[3])
    assert json.loads(done.stdout) == [
        dict(names = ["A", "B", "C", "D"], scores = [28400, 21700, 9500, 40400]),
        None,
        None,
        None,
        dict(names = ["A", "B", "C"], scores = [27100, 41000, 36900]),
    ]
