# SPDX-License-Identifier: CPAL-1.0
import asyncio
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from miai.riichi.game_logs import GameLogs
from miai.riichi.job_events import classify
from miai.riichi.local import riichi_city
from miai.riichi.local.analysis import read_desktop_link
from miai.riichi.messages import Kind
from miai.riichi.review_requests import RIICHI_CITY, LogOrigins, game_id, link_in
from miai.riichi.worker.warmup import SAMPLES
from miai.server.database import Database
from miai.server.errors import PlayerError

GAME = "a123456789b123456789"


def test_city_references():
    assert riichi_city.parse(GAME) == (GAME, None)
    assert riichi_city.parse(GAME + "@0") == (GAME, 0)
    assert riichi_city.parse(link_in(f"牌谱 https://www.mahjong-jp.com/replay/{GAME}@3。")) == (GAME, 3)
    assert riichi_city.parse(f"https://riichicity.com/loglibrary/detail/123?paipu={GAME}%402") == (GAME, 2)
    assert riichi_city.parse(f"https://riichicity.com.example/replay/{GAME}") is None
    assert riichi_city.parse("2026010112gm-0001-0000-00000001") is None
    assert riichi_city.parse(GAME + "@4") is None
    for part in (GAME + "@4", GAME + "&recordId=" + GAME, "bad"):
        with pytest.raises(PlayerError, match = "Riichi City"):
            riichi_city.parse("https://mahjong-jp.com/?paipu=" + part)


@pytest.mark.parametrize("padding", [[], [""]])
def test_sanma_seats_and_original_record(padding):
    log = json.loads(SAMPLES[0].read_bytes())
    log.update(ref = GAME, ratingc = "PF3", rule = dict(disp = "3-Player South", aka = 1),
               name = ["A", "B", "C", *padding])
    data = json.dumps(log).encode()
    for seat in (None, 0, 1, 2):
        assert riichi_city.decode(data, GAME, seat) == dict(log = log, seat = seat)
    with pytest.raises(PlayerError) as error:
        riichi_city.decode(data, GAME, 3)
    assert error.value.code == "link_unrecognized"


def test_desktop_read_keeps_original_and_seat_local(monkeypatch, tmp_path):
    log = dict(json.loads(SAMPLES[1].read_bytes()), ref = GAME, rule = dict(disp = "4-Player South", aka = 1))

    def convert(request):
        assert request.method == "POST" and str(request.url) == riichi_city.CONVERTER
        assert json.loads(request.content) == {"log_id": GAME}
        return httpx.Response(200, json = log)

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport = httpx.MockTransport(convert), **kw))
    logs = GameLogs(tmp_path / "games")
    path = tmp_path / "viewer.sqlite"
    with closing(Database(path)) as db:
        state = SimpleNamespace(logs = logs, origins = LogOrigins(db), request_facts = lambda _: {})
        request = SimpleNamespace(app = SimpleNamespace(state = SimpleNamespace(gateway = state)),
                                  receive = asyncio.Event().wait)
        result = asyncio.run(read_desktop_link(request, GAME + "@2", pending = None))
        assert json.loads(result.body) == dict(log = log, seat = 2)
    with closing(Database(path)) as db:
        source = LogOrigins(db).of(log)
        assert source == RIICHI_CITY
        assert classify(Kind.PREPARE, source) == classify(Kind.REVIEW, source) == "review"
        assert json.loads(logs.read(game_id(log))) == log


@pytest.mark.parametrize("payload", [b"not JSON", b'{"ref":"wrong"}', b'{}'])
def test_untrusted_record_is_not_kept(monkeypatch, payload):
    monkeypatch.setattr(riichi_city, "fetch", AsyncMock(return_value = payload))
    with pytest.raises(PlayerError) as error:
        asyncio.run(riichi_city.read_link(GAME, None, logs = None, origins = None))
    assert error.value.code == "log_fetch_failed"


@pytest.mark.parametrize("status, code", [(404, "log_not_found"), (503, "log_fetch_failed"), (200, "log_too_long")])
def test_converter_errors(monkeypatch, status, code):
    client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _: httpx.Response(status, content = b"oversize"))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport = transport, **kw))
    monkeypatch.setattr(riichi_city, "MAX_BYTES", 4)
    with pytest.raises(PlayerError) as error:
        asyncio.run(riichi_city.read_link(GAME, None, logs = None, origins = None))
    assert error.value.code == code
