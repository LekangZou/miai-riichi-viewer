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
"""Desktop Mahjong Soul imports against a scripted site, with no network or challenge computation."""

import asyncio
from contextlib import closing
from functools import partial
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from miai.riichi.game_logs import GameLogs
from miai.riichi.local import majsoul
from miai.riichi.local.analysis import read_desktop_link
from miai.riichi.review_requests import LogOrigins
from miai.server.broker.commands import digest
from miai.server.database import Database
from miai.server.errors import PlayerError, error_envelope

LINK = 'https://game.maj-soul.com/1/?paipu=fixture'
RECORD = dict(log = dict(name = ['東', '南', '西'], log = [[]]), seat = None)
RECEIPT = dict(receipt = 'pending')


@pytest.fixture
def local(monkeypatch, tmp_path):
    challenge = Mock()
    challenge.Challenge.from_dict.return_value.parameters.data = RECEIPT
    challenge.Payload.return_value.to_base64.return_value = 'test-proof'
    monkeypatch.setattr(majsoul, 'altcha', challenge)
    with closing(Database(tmp_path / 'viewer.sqlite')) as database:
        yield dict(pending = majsoul.PendingReads(database), logs = GameLogs(tmp_path / 'games'),
                   origins = LogOrigins(database))


@pytest.fixture
def read(monkeypatch, local):
    monkeypatch.setattr(majsoul.asyncio, 'sleep', AsyncMock())
    client = httpx.AsyncClient

    def run(*responses):
        replies = iter((httpx.Response(200, json = {}), *responses))
        calls = []

        def send(request):
            calls.append((request.method, str(request.url)))
            if request.method == 'POST':
                assert json.loads(request.content) == dict(link = LINK)
                assert 'x-miai-receipt' not in request.headers
                if request.url.path == '/api/logs':
                    assert local['pending'].lookup(digest(LINK)) == RECEIPT
                    assert request.headers['x-miai-proof'] == 'test-proof'
            else:
                assert request.headers['x-miai-receipt'] == RECEIPT['receipt']
                assert 'x-miai-proof' not in request.headers
            answer = next(replies, None)
            assert answer is not None, f'Unexpected extra request: {calls}'
            if isinstance(answer, httpx.TransportError):
                raise answer
            return answer

        monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(client, transport = httpx.MockTransport(send)))
        try:
            return asyncio.run(majsoul.read_link(LINK, **local))
        finally:
            assert calls == [('POST', majsoul.ORIGIN + '/api/logs/challenge'), ('POST', majsoul.ORIGIN + '/api/logs')] + [
                ('GET', majsoul.ORIGIN + '/api/commands')] * (len(responses) - 1)

    return run


def test_transient_outages_retry_only_the_receipt_and_do_not_guess_a_seat(read):
    answer = read(httpx.Response(202, json = RECEIPT),
                  httpx.Response(503, headers = {'X-Miai-Retry': 'handover'}),
                  httpx.ReadError('connection lost'), httpx.Response(202, json = RECEIPT),
                  httpx.Response(200, json = RECORD))
    assert answer == RECORD


@pytest.mark.parametrize('status', [502, 503, 504])
def test_proxy_failure_after_acceptance_retries_the_receipt(read, status):
    answer = read(httpx.Response(202, json = RECEIPT), httpx.Response(status, text = 'upstream unavailable'),
                  httpx.Response(200, json = RECORD))
    assert answer == RECORD


def test_malformed_service_reply_is_not_a_proxy_outage(read, local):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.Response(503, headers = {'X-Miai-Protocol': 'fixture'}))
    assert refusal.value.code == 'log_fetch_failed'
    assert local['pending'].lookup(digest(LINK)) == RECEIPT


@pytest.mark.parametrize(('status', 'code'), [(500, 'internal_error'), (503, 'service_unavailable')])
def test_a_site_error_is_not_a_final_record_refusal(read, local, status, code):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.Response(status, json = error_envelope(code, 'Unavailable')))
    assert refusal.value.code == code
    assert local['pending'].lookup(digest(LINK)) == RECEIPT


def test_pending_response_resets_the_outage_window(read, monkeypatch):
    monkeypatch.setattr(majsoul, 'time', SimpleNamespace(monotonic = Mock(side_effect = [10., 45.])))
    answer = read(httpx.Response(202, json = RECEIPT), httpx.ReadTimeout('first outage'),
                  httpx.Response(202, json = RECEIPT), httpx.ReadTimeout('second outage'),
                  httpx.Response(200, json = RECORD))
    assert answer == RECORD


def test_continuous_outage_ends_with_busy_after_thirty_seconds(read, local, monkeypatch):
    monkeypatch.setattr(majsoul, 'time', SimpleNamespace(monotonic = Mock(side_effect = [10., 39., 40.])))
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.ConnectError('offline'), httpx.ReadTimeout('offline'),
             httpx.ReadTimeout('offline'))
    assert refusal.value.code == 'log_fetch_busy'
    assert local['pending'].lookup(digest(LINK)) == RECEIPT


def test_immediate_result_keeps_dealer_viewpoint(read, local):
    answer = dict(RECORD, seat = 0)
    assert read(httpx.Response(200, json = answer)) == answer
    assert local['pending'].lookup(digest(LINK)) is None


@pytest.mark.parametrize('response', [
    httpx.ReadTimeout('lost acknowledgement'), httpx.Response(503, text = 'gateway unavailable'),
    httpx.Response(503, headers = {'X-Miai-Retry': 'handover'}),
])
def test_lost_submission_acknowledgement_resumes_the_signed_receipt(read, local, response):
    assert read(response, httpx.Response(202, json = RECEIPT), httpx.Response(200, json = RECORD)) == RECORD
    assert local['pending'].lookup(digest(LINK)) is None


@pytest.mark.parametrize('response', [
    httpx.Response(202, json = {}), httpx.Response(200, json = {'log': RECORD['log']}),
    httpx.Response(202, json = dict(receipt = 'other')),
])
def test_malformed_acknowledgement_neither_resubmits_nor_replaces_the_receipt(read, local, response):
    with pytest.raises(PlayerError) as refusal:
        read(response)
    assert refusal.value.code == 'log_fetch_failed'
    assert local['pending'].lookup(digest(LINK)) == RECEIPT


@pytest.mark.parametrize(('status', 'code'), [(403, 'human_check_failed'), (429, 'link_limit'), (503, 'log_fetch_busy')])
def test_explicit_refusal_does_not_leave_an_unissued_receipt(read, local, status, code):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(status, json = error_envelope(code, 'Refused')))
    assert refusal.value.code == code
    assert local['pending'].lookup(digest(LINK)) is None


def test_no_submission_without_durable_receipt(local, monkeypatch):
    paths = []
    def site(request):
        paths.append(request.url.path)
        return httpx.Response(200, json = {})
    monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(httpx.AsyncClient, transport = httpx.MockTransport(site)))
    monkeypatch.setattr(local['pending'], 'save', Mock(side_effect = OSError('disk full')))
    with pytest.raises(OSError):
        asyncio.run(majsoul.read_link(LINK, **local))
    assert paths == ['/api/logs/challenge']


@pytest.mark.parametrize(('status', 'code'), [(404, 'log_not_found'), (429, 'link_limit'), (502, 'log_fetch_failed'),
                                              (503, 'log_fetch_quota'), (503, 'log_fetch_busy')])
def test_business_refusals_keep_their_code_and_end_polling(read, local, status, code):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.Response(status, json = error_envelope(code, 'Refused')))
    assert (refusal.value.code, refusal.value.message) == (code, 'Refused')
    assert local['pending'].lookup(digest(LINK)) is None


def test_unknown_receipt_allows_a_fresh_explicit_read_without_reposting(read, local):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT),
             httpx.Response(404, json = error_envelope('invalid_request', 'Unknown receipt.')))
    assert refusal.value.code == 'invalid_request'
    assert local['pending'].lookup(digest(LINK)) is None
    assert read(httpx.Response(200, json = RECORD)) == RECORD


def test_a_failed_library_write_keeps_the_original_receipt(read, local, monkeypatch):
    with monkeypatch.context() as failed:
        failed.setattr(local['origins'], 'note', Mock(side_effect = OSError('disk full')))
        with pytest.raises(OSError):
            read(httpx.Response(202, json = RECEIPT), httpx.Response(200, json = RECORD))
    assert local['pending'].lookup(digest(LINK)) == RECEIPT


async def disconnected_page(local, close):
    async def receive():
        await close.wait()
        return {'type': 'http.disconnect'}
    gateway = SimpleNamespace(request_facts = lambda request: {}, logs = local['logs'], origins = local['origins'])
    request = SimpleNamespace(app = SimpleNamespace(state = SimpleNamespace(gateway = gateway)), receive = receive)
    response = await asyncio.wait_for(read_desktop_link(request, LINK, pending = local['pending']), 3)
    assert response.status_code == 499


def test_disconnecting_during_proof_stops_waiting_without_submitting(local, monkeypatch):
    release, stopped = Event(), Event()
    async def run():
        loop, close = asyncio.get_running_loop(), asyncio.Event()
        def solve(challenge, derive):
            derive(challenge.parameters, b'', b'')
            loop.call_soon_threadsafe(close.set)
            assert release.wait(5)
            try:
                derive(challenge.parameters, b'', b'')
            except asyncio.CancelledError:
                stopped.set()
                raise
            return Mock()
        def site(request):
            assert request.url.path == '/api/logs/challenge'
            return httpx.Response(200, json = {})
        majsoul.altcha.solve_challenge.side_effect = solve
        monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(httpx.AsyncClient, transport = httpx.MockTransport(site)))
        try:
            await disconnected_page(local, close)
        finally:
            release.set()
    asyncio.run(run())
    assert stopped.is_set()
    majsoul.altcha.derive_key_pbkdf2.assert_called_once()
    majsoul.altcha.Payload.assert_not_called()
    assert local['pending'].lookup(digest(LINK)) is None


def test_disconnect_processed_just_before_proof_completes_does_not_submit(local, monkeypatch):
    close = asyncio.Event()
    threaded = asyncio.to_thread
    paths = []
    async def finish(fn, *args):
        if fn is majsoul.altcha.solve_challenge:
            close.set()
            await asyncio.sleep(0)
            return Mock()
        return await threaded(fn, *args)
    def site(request):
        paths.append(request.url.path)
        return httpx.Response(200, json = {})
    monkeypatch.setattr(majsoul.asyncio, 'to_thread', finish)
    monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(httpx.AsyncClient, transport = httpx.MockTransport(site)))
    asyncio.run(disconnected_page(local, close))
    assert paths == ['/api/logs/challenge']


def test_cancellation_during_submission_keeps_the_receipt_before_detaching(local, monkeypatch):
    async def run():
        posted = asyncio.Event()
        respond = asyncio.Event()
        accepted = asyncio.Event()
        async def site(request):
            if request.url.path == '/api/logs/challenge':
                return httpx.Response(200, json = {})
            assert request.url.path == '/api/logs'
            posted.set()
            await respond.wait()
            accepted.set()
            return httpx.Response(202, json = RECEIPT)
        monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(httpx.AsyncClient, transport = httpx.MockTransport(site)))
        task = asyncio.create_task(majsoul.read_link(LINK, **local))
        await asyncio.wait_for(posted.wait(), 3)
        # Window disconnect, followed by shutdown while the HTTP request is in flight.
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.sleep(0)
        respond.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert accepted.is_set()
    asyncio.run(run())
    assert local['pending'].lookup(digest(LINK)) == RECEIPT


def test_disconnecting_during_polling_leaves_only_the_receipt_to_resume(local, monkeypatch):
    local['pending'].save(digest(LINK), RECEIPT['receipt'])
    async def run():
        close = asyncio.Event()
        def site(request):
            assert request.method == 'GET' and request.headers['x-miai-receipt'] == RECEIPT['receipt']
            if not close.is_set():
                close.set()
                return httpx.Response(202, json = RECEIPT)
            return httpx.Response(200, json = RECORD)
        monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(httpx.AsyncClient, transport = httpx.MockTransport(site)))
        await disconnected_page(local, close)
        assert local['pending'].lookup(digest(LINK)) == RECEIPT
        assert await majsoul.read_link(LINK, **local) == RECORD
        assert local['pending'].lookup(digest(LINK)) is None
    asyncio.run(run())


def test_two_windows_join_one_submission_and_a_late_reply_cannot_clear_a_newer_read(local, monkeypatch):
    async def run():
        arrived = asyncio.Event()
        release = asyncio.Event()
        async def site(request):
            if request.url.path == '/api/logs/challenge':
                return httpx.Response(200, json = {})
            if request.url.path == '/api/logs':
                return httpx.Response(202, json = RECEIPT)
            assert request.headers['x-miai-receipt'] == RECEIPT['receipt']
            if not arrived.is_set():
                arrived.set()
                await release.wait()
            return httpx.Response(200, json = RECORD)
        monkeypatch.setattr(majsoul.httpx, 'AsyncClient', partial(httpx.AsyncClient, transport = httpx.MockTransport(site)))
        first = asyncio.create_task(majsoul.read_link(LINK, **local))
        await asyncio.wait_for(arrived.wait(), 3)
        assert await asyncio.wait_for(majsoul.read_link(LINK, **local), 3) == RECORD
        local['pending'].save(digest(LINK), 'next')
        release.set()
        assert await first == RECORD
        assert local['pending'].lookup(digest(LINK)) == dict(receipt = 'next')
        majsoul.altcha.solve_challenge.assert_called_once()
    asyncio.run(run())
