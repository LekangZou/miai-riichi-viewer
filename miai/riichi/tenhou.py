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
"""Tenhou game links: which log a link names.

Only tenhou.net links are followed, and the fetch worker reads only Tenhou's own log endpoint for them
(``worker/tenhou_mjlog.py``), so the server never fetches an address a visitor chose.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass

from miai.server.errors import PlayerError

LOG_ID = re.compile(r"^\d{10}gm-[0-9a-f]{4}-[0-9a-f]{4,5}-[0-9a-f]{8}$")


@dataclass(frozen = True)
class TenhouLink:
    log_id: str
    seat: int | None  # the viewing seat a `tw` parameter names


def parse_link(text: str) -> TenhouLink:
    """The log a tenhou.net link names (``?log=...&tw=n``); a bare log id is accepted too."""

    text = text.strip()
    if LOG_ID.match(text):
        return TenhouLink(text, None)
    url = urllib.parse.urlsplit(text)
    host = (url.hostname or "").lower()
    if url.scheme not in ("http", "https") or host not in ("tenhou.net", "www.tenhou.net"):
        raise PlayerError("link_unrecognized", "Only tenhou.net game links can be read.")
    query = urllib.parse.parse_qs(url.query or url.fragment.lstrip("?"))
    log_id = (query.get("log") or [""])[0]
    if not LOG_ID.match(log_id):
        raise PlayerError("link_unrecognized", f"The link names no Tenhou log: {text!r}.")
    seat = (query.get("tw") or [None])[0]
    if seat is not None and seat not in ("0", "1", "2", "3"):
        raise PlayerError("link_unrecognized", f"The link's seat {seat!r} is not 0..3.")
    return TenhouLink(log_id, None if seat is None else int(seat))
