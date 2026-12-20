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
from functools import partial
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from miai.riichi.local import majsoul
from miai.server.errors import PlayerError, error_envelope

LINK = 'https://game.maj-soul.com/1/?paipu=fixture'
RECORD = dict(log = dict(name = ['東', '南', '西'], log = [[]]), seat = None)
RECEIPT = dict(receipt = 'pending')


@pytest.fixture
def read(monkeypatch):
    challenge = Mock()
    challenge.Payload.return_value.to_base64.return_value = 'test-proof'
    monkeypatch.setattr(majsoul, 'altcha', challenge)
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
            return asyncio.run(majsoul.read_link(LINK))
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


def test_malformed_service_reply_is_not_a_proxy_outage(read):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.Response(503, headers = {'X-Miai-Protocol': 'fixture'}))
    assert refusal.value.code == 'log_fetch_failed'


def test_pending_response_resets_the_outage_window(read, monkeypatch):
    monkeypatch.setattr(majsoul, 'time', SimpleNamespace(monotonic = Mock(side_effect = [10., 45.])))
    answer = read(httpx.Response(202, json = RECEIPT), httpx.ReadTimeout('first outage'),
                  httpx.Response(202, json = RECEIPT), httpx.ReadTimeout('second outage'),
                  httpx.Response(200, json = RECORD))
    assert answer == RECORD


def test_continuous_outage_ends_with_busy_after_thirty_seconds(read, monkeypatch):
    monkeypatch.setattr(majsoul, 'time', SimpleNamespace(monotonic = Mock(side_effect = [10., 39., 40.])))
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.ConnectError('offline'), httpx.ReadTimeout('offline'),
             httpx.ReadTimeout('offline'))
    assert refusal.value.code == 'log_fetch_busy'


def test_immediate_result_keeps_dealer_viewpoint(read):
    answer = dict(RECORD, seat = 0)
    assert read(httpx.Response(200, json = answer)) == answer


@pytest.mark.parametrize('response', [
    httpx.ReadTimeout('lost acknowledgement'), httpx.Response(503, text = 'gateway unavailable'),
    httpx.Response(202, json = {}), httpx.Response(200, json = {'log': RECORD['log']}),
])
def test_uncertain_or_malformed_response_never_resubmits(read, response):
    with pytest.raises(PlayerError) as refusal:
        read(response)
    assert refusal.value.code == 'log_fetch_failed'


@pytest.mark.parametrize(('status', 'code'), [(404, 'log_not_found'), (429, 'link_limit'), (502, 'log_fetch_failed'),
                                              (503, 'log_fetch_quota'), (503, 'log_fetch_busy')])
def test_business_refusals_keep_their_code_and_end_polling(read, status, code):
    with pytest.raises(PlayerError) as refusal:
        read(httpx.Response(202, json = RECEIPT), httpx.Response(status, json = error_envelope(code, 'Refused')))
    assert (refusal.value.code, refusal.value.message) == (code, 'Refused')
