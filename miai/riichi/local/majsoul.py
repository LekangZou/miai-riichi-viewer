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
from threading import Event
import time
from typing import get_args

import altcha
import httpx
from pydantic import TypeAdapter, ValidationError

from miai.riichi.game_logs import GameLogs
from miai.riichi.review_requests import MAJSOUL, LogOrigins
from miai.riichi.wire import ReadLink
from miai.riichi.worker.records import READ_LINK
from miai.server.broker.commands import Receipt, digest
from miai.server.database import Database
from miai.server.errors import AnalysisRefusal, PlayerError
from miai.server.thread_work import run_threaded
from miai.server.wire import ErrorEnvelope

ORIGIN = "https://riichi.miai.moe"
ERROR = TypeAdapter(ErrorEnvelope)
RECEIPT = TypeAdapter(Receipt)


class PendingReads:
    """The private site receipt for an unfinished import, keyed by the entire share including its seat."""

    def __init__(self, database: Database) -> None:
        self.database = database
        with database.connection() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS desktop_link_receipts (
                link_digest BLOB PRIMARY KEY, receipt TEXT NOT NULL)""")

    def lookup(self, key: bytes) -> Receipt | None:
        with self.database.connection() as conn:
            row = conn.execute("SELECT receipt FROM desktop_link_receipts WHERE link_digest = ?", (key,)).fetchone()
            return None if row is None else Receipt(receipt = row[0])

    def save(self, key: bytes, receipt: str) -> None:
        with self.database.write_transaction() as conn:
            conn.execute("INSERT INTO desktop_link_receipts VALUES (?, ?)", (key, receipt))

    def release(self, key: bytes, receipt: str) -> None:
        # Another window might already have finished this read and started a new one.
        with self.database.write_transaction() as conn:
            conn.execute("DELETE FROM desktop_link_receipts WHERE link_digest = ? AND receipt = ?", (key, receipt))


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


async def result(client: httpx.AsyncClient, receipt: str) -> httpx.Response:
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
        if response.status_code != 202:
            return response
        unavailable = None
        await asyncio.sleep(.1)


async def check_read(response: httpx.Response, pending: PendingReads, key: bytes, token: str) -> None:
    try:
        check(response)
    except PlayerError as error:
        # A record refusal or an unknown receipt ends polling. Keep the receipt on site errors.
        unknown = response.status_code == 404 and error.code == "invalid_request"
        if unknown or error.code in get_args(AnalysisRefusal):
            await run_threaded(pending.release, key, token)
        raise


async def solve(challenge: altcha.Challenge) -> altcha.Solution:
    """Cancel at the next ALTCHA derivation when the window stops reading."""
    stopped = Event()

    def derive(parameters: altcha.ChallengeParameters, salt: bytes, password: bytes) -> bytes:
        if stopped.is_set():
            raise asyncio.CancelledError
        return altcha.derive_key_pbkdf2(parameters, salt, password)

    try:
        solution = await asyncio.to_thread(altcha.solve_challenge, challenge, derive)
    except asyncio.CancelledError:
        stopped.set()
        raise
    if solution is None:
        raise PlayerError("human_check_failed", "The link check did not complete.")
    return solution


async def begin(client: httpx.AsyncClient, pending: PendingReads, link: str, key: bytes) -> tuple[str, ReadLink | None]:
    """Save the signed receipt before sending. Other windows and later sessions only look up that read."""
    async with pending.database.exclusive("link:" + key.hex()):
        existing = await asyncio.to_thread(pending.lookup, key)
        if existing is not None:
            return existing["receipt"], None
        body = {"link": link}
        offered = await client.post("/api/logs/challenge", json = body)
        check(offered)
        challenge = altcha.Challenge.from_dict(offered.json())
        token = RECEIPT.validate_python(challenge.parameters.data)["receipt"]
        solution = await solve(challenge)
        proof = altcha.Payload(challenge, solution).to_base64()

        async def submit() -> tuple[str, ReadLink | None]:
            await asyncio.to_thread(pending.save, key, token)
            try:
                response = await client.post("/api/logs", json = body, headers = {"X-Miai-Proof": proof})
            except httpx.TransportError:
                return token, None
            if retry_receipt(response):
                return token, None
            await check_read(response, pending, key, token)
            if response.status_code != 202:
                return token, READ_LINK.validate_json(response.content)
            if RECEIPT.validate_json(response.content)["receipt"] != token:
                raise ValueError("The site acknowledged a different read.")
            return token, None

        sending = asyncio.create_task(submit())
        try:
            return await asyncio.shield(sending)
        except asyncio.CancelledError:
            await sending
            raise


async def read_link(link: str, *, pending: PendingReads, logs: GameLogs, origins: LogOrigins) -> ReadLink:
    key = digest(link)
    try:
        async with httpx.AsyncClient(base_url = ORIGIN) as client:
            token, answer = await begin(client, pending, link, key)
            if answer is None:
                response = await result(client, token)
                await check_read(response, pending, key, token)
                answer = READ_LINK.validate_json(response.content)
    except PlayerError:
        raise
    except (httpx.HTTPError, KeyError, AttributeError, TypeError, ValueError) as error:
        raise PlayerError("log_fetch_failed", "Could not read the game record.") from error

    def keep() -> None:
        logs.put(answer["log"])
        origins.note(answer["log"], MAJSOUL)
        pending.release(key, token)

    await run_threaded(keep)
    return answer
