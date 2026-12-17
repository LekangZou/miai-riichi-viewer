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
"""A human check (Cloudflare Turnstile) in front of the requests that cost the service work.

Reading a link and asking for a review each need a fresh Turnstile token, sent in the X-Human-Check header and
verified once with Cloudflare's siteverify; a token is good for one request. The site key is public and the page
reads it from GET /api/human-check; the secret lives in a root-only file outside every repository. A server run
without both (a local one) asks for no check.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from miai.server.errors import PlayerError

log = logging.getLogger("miai.riichi.server")

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT_SECONDS = 10
HEADER = "X-Human-Check"


def make_human_check(site_key: str | None, secret_file: str | None, hostname: str | None = None) -> "HumanCheck | None":
    if not site_key and not secret_file:
        if hostname:
            raise ValueError("A human check hostname requires both the Turnstile site key and its secret file.")
        return None
    if not site_key or not secret_file:
        raise ValueError("A human check needs both the Turnstile site key and its secret file.")
    return HumanCheck(site_key, secret_file, hostname = hostname)


class HumanCheck:
    """Verifies the page's Turnstile tokens against one widget's secret."""

    def __init__(self, site_key: str, secret_file: str, *, hostname: str | None = None):
        self.site_key = site_key
        # Saved by hand, perhaps with a byte-order mark or a line end: the secret is the text inside.
        self.secret = Path(secret_file).read_text(encoding = "utf-8-sig").strip()
        if not self.site_key or not self.secret:
            raise ValueError("A human check needs the widget's site key and a secret file that holds its secret.")
        if hostname is not None:
            hostname = hostname.strip()
            if not hostname:
                raise ValueError("A human check hostname cannot be empty.")
        self.hostname = hostname

    def verify(self, token: str | None, *, remoteip: str | None = None) -> str | None:
        """The custom data the page's widget put in the token, or None, once Cloudflare accepts it; a
        coded refusal otherwise. Blocks: run it in a thread."""

        if not token:
            raise PlayerError("human_check_failed", "The request carries no human check.")
        form = dict(secret = self.secret, response = token)
        if remoteip:
            form["remoteip"] = remoteip
        body = urllib.parse.urlencode(form).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(SITEVERIFY, data = body), timeout = TIMEOUT_SECONDS) as answer:
                outcome = json.load(answer)
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            # Cloudflare could not answer: the request is refused like an unchecked one, and the page may try again.
            log.warning("Turnstile siteverify failed: %s", error)
            raise PlayerError("human_check_failed", "The human check could not be confirmed.") from None
        if not outcome.get("success"):
            log.info("A human check was refused (%s).", ", ".join(outcome.get("error-codes") or ["no code"]))
            raise PlayerError("human_check_failed", "The human check did not pass.")
        if self.hostname is not None:
            actual = outcome.get("hostname")
            if not isinstance(actual, str) or actual.lower() != self.hostname.lower():
                log.info("A human check returned unexpected hostname %r (expected %r).", actual, self.hostname)
                raise PlayerError("human_check_failed", "The human check did not pass.")
        cdata = outcome.get("cdata")
        return cdata if isinstance(cdata, str) and cdata else None
