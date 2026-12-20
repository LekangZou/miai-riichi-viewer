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
"""Read a Mahjong Soul link on request. Only the game and the selected seat come back to the local form."""

from __future__ import annotations

import asyncio
import time

import altcha
import httpx
from pydantic import TypeAdapter, ValidationError

from miai.riichi.wire import ReadLink
from miai.riichi.worker.records import READ_LINK
from miai.server.broker.commands import Receipt
from miai.server.errors import PlayerError
from miai.server.wire import ErrorEnvelope

ORIGIN = "https://riichi.miai.moe"
ERROR = TypeAdapter(ErrorEnvelope)
RECEIPT = TypeAdapter(Receipt)


def check(response: httpx.Response) -> None:
    if not response.is_success:
        detail = ERROR.validate_json(response.content)["detail"]
        raise PlayerError(detail["code"], detail["message"])


def retry_receipt(response: httpx.Response) -> bool:
    if response.status_code == 503 and response.headers.get("x-miai-retry") == "handover":
        return True
    if response.status_code not in (502, 503, 504) or "x-miai-protocol" in response.headers:
        return False
    # A proxy can lose a read during a switch. A structured refusal is still the site's final answer.
    try:
        ERROR.validate_json(response.content)
    except ValidationError:
        return True
    return False


async def result(client: httpx.AsyncClient, receipt: str) -> ReadLink:
    """Across a server handover retry only the read, never the submission."""
    unavailable = None
    while True:
        try:
            response = await client.get("/api/commands", headers = {"X-Miai-Receipt": receipt})
        except httpx.TransportError:
            response = None
        if response is None or retry_receipt(response):
            now = time.monotonic()
            if unavailable is None:
                unavailable = now
            if now - unavailable >= 30:
                raise PlayerError("log_fetch_busy", "The game record service is unavailable.")
            await asyncio.sleep(1)
            continue
        check(response)
        if response.status_code != 202:
            return READ_LINK.validate_json(response.content)
        unavailable = None
        await asyncio.sleep(.1)


async def read_link(link: str) -> ReadLink:
    body = {"link": link}
    try:
        async with httpx.AsyncClient(base_url = ORIGIN) as client:
            offered = await client.post("/api/logs/challenge", json = body)
            check(offered)
            challenge = altcha.Challenge.from_dict(offered.json())
            solution = await asyncio.to_thread(altcha.solve_challenge, challenge)
            if solution is None:
                raise PlayerError("human_check_failed", "The link check did not complete.")
            proof = altcha.Payload(challenge, solution).to_base64()
            response = await client.post("/api/logs", json = body, headers = {"X-Miai-Proof": proof})
            check(response)
            if response.status_code == 202:
                return await result(client, RECEIPT.validate_json(response.content)["receipt"])
            return READ_LINK.validate_json(response.content)
    except PlayerError:
        raise
    except (httpx.HTTPError, KeyError, AttributeError, TypeError, ValueError) as error:
        raise PlayerError("log_fetch_failed", "Could not read the game record.") from error
