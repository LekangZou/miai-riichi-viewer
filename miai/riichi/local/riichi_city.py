# SPDX-License-Identifier: CPAL-1.0
"""Read Riichi City records via the public rc.honk.li Tenhou converter."""

import asyncio
import json
import re
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
from fastapi.responses import JSONResponse

from miai.riichi.game_logs import GameLogs
from miai.riichi.review_requests import RIICHI_CITY, LogOrigins
from miai.riichi.worker.import_log import read_import
from miai.riichi.wire import ReadLink
from miai.server.errors import PlayerError
from miai.server.thread_work import run_threaded

CONVERTER = "https://rc.honk.li/api/log"
MAX_BYTES = 4 * 1024 * 1024
RECORD = re.compile(r"([a-zA-Z0-9]{20})(?:@([0-3]))?")


def parse(text: str) -> tuple[str, int | None] | None:
    """Recognize a direct ID or a single unambiguous official share link."""
    match = RECORD.fullmatch(text)
    if not match:
        link = urlsplit(text)
        if link.hostname not in ("mahjong-jp.com", "www.mahjong-jp.com", "riichicity.com", "www.riichicity.com"):
            return None
        query = parse_qs(link.query, keep_blank_values = True)
        keys = ("paipu", "record_id", "recordId", "game_id", "replay", "log_id", "keyValue")
        ids = [value for key in keys for value in query.get(key, [])]
        path = re.fullmatch(r"/replay/([^/]+)/?", link.path)
        if path:
            ids.append(unquote(path[1]))
        if link.scheme == "https" and link.netloc.lower() == link.hostname and len(ids) == 1:
            match = RECORD.fullmatch(ids[0])
        if not match:
            raise PlayerError("link_unrecognized", "Expected a Riichi City record ID or share link.")
    return match[1], int(match[2]) if match[2] else None


async def fetch(game: str) -> bytearray:
    data = bytearray()
    async with asyncio.timeout(45), httpx.AsyncClient(timeout = 30) as client:
        async with client.stream("POST", CONVERTER, json = {"log_id": game}) as response:
            # The ID is well formed here, so the converter refuses it only when it has no such game.
            if response.status_code == 422:
                raise PlayerError("log_not_found", "Riichi City record not found.")
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                if len(data) + len(chunk) > MAX_BYTES:
                    raise PlayerError("log_too_long", "Riichi City record is too large.")
                data.extend(chunk)
    return data


def decode(data: bytearray, game: str, seat: int | None) -> ReadLink:
    log = json.loads(data)
    if not isinstance(log, dict) or log.get("ref") != game:
        raise ValueError("Unexpected Riichi City record.")
    names = log.get("name")
    if not isinstance(names, list) or len(names) not in (3, 4) or not all(isinstance(n, str) for n in names):
        raise PlayerError("log_unsupported", "Expected three or four Riichi City players.")
    # CityLogs pads sanma with an empty fourth name. Let the review reader count the actual seats.
    players = len(read_import(log).names)
    if len(names) < players or any(names[players:]):
        raise PlayerError("log_unsupported", "The player list does not match the recorded game.")
    if seat is not None and seat >= players:
        raise PlayerError("link_unrecognized", "Choose a seat in this game or remove the seat suffix.")
    return ReadLink(log = log, seat = seat)


async def read_link(game: str, seat: int | None, *, logs: GameLogs, origins: LogOrigins) -> JSONResponse:
    try:
        answer = await run_threaded(decode, await fetch(game), game, seat)
        response = JSONResponse(answer)
    except PlayerError:
        raise
    except (httpx.HTTPError, TimeoutError, ValueError, RecursionError) as error:
        raise PlayerError("log_fetch_failed", "Could not read the Riichi City record.") from error
    await run_threaded(logs.keep_link, answer, RIICHI_CITY, origins)
    return response
