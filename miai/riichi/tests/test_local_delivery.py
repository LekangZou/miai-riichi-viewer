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
"""Durable desktop queue records, including work left pending across an update."""

import asyncio
from contextlib import closing
import json

from miai.riichi.broker_game import RIICHI
from miai.riichi.local.records import LocalSender
from miai.riichi.messages import Kind, PrepareRun, REVIEW_QUEUE, ReviewRun
from miai.server.broker.events import JobEvents
from miai.server.broker.local import LocalClient
from miai.server.broker.messages import JobMessage, Message, MessagePriority
from miai.server.broker.topology import Topology
from miai.server.database import Database
from miai.server.faults import Faults


def test_pending_steps_keep_their_priority_order_and_attempt_across_restarts(tmp_path):
    path = tmp_path / 'library.sqlite'
    topology = Topology.load()
    sender = LocalSender()
    faults = Faults(None, service = 'riichi', request_log = sender)
    schemas = RIICHI.schemas
    events = JobEvents(sender, faults, topology, classifiers = {'riichi': RIICHI.classify}, schemas = schemas)
    queue = 'riichi.prepare.v4'
    request_id = '1800000000.123-' + 'a' * 32
    request = ReviewRun(log = {'name': ['東', '南', '西']}, seat = 0, mode = 'first', client = None,
                        source = 'pasted', miai_seats = [])
    body = PrepareRun(target = REVIEW_QUEUE, request = request)

    async def run():
        with closing(Database(path)) as db:
            client = LocalClient(db, topology, events = events, schemas = schemas)
            # The previous desktop stored this row, took it twice, then exited before acknowledgement.
            fields = dict(request_id = request_id, enqueued_at_us = 1800000000123456, kind = 'analysis.prepare',
                          schema = 1, job_step = 7)
            with db.write_transaction() as conn:
                conn.execute("""INSERT INTO local_deliveries (queue, message_id, headers, body, priority, deliveries)
                    VALUES (?, ?, ?, ?, 0, 2)""", (queue, 'old', json.dumps(fields), body.model_dump_json().encode()))
            for id, priority in (('first', MessagePriority.HIGH), ('second', MessagePriority.HIGH),
                                 ('last', MessagePriority.NORMAL)):
                message = Message(id, request_id, 1800000000.123456, Kind.PREPARE, body, schemas = schemas)
                await client.publish(queue, JobMessage.at_step(message, 8, schemas = schemas), priority = priority)
            first = client.take(queue)
            assert first.message_id == 'first' and first.attempt == 0
            # Simulate an exit without acknowledgement. No in-memory notice remains on reopen.
        with closing(Database(path)) as db:
            client = LocalClient(db, topology, events = events, schemas = schemas)
            again = client.take(queue)
            assert again.message_id == 'first' and again.attempt == 1
            await again.requeue()
            for id, attempt in (('first', 2), ('second', 0), ('old', 2), ('last', 0)):
                delivery = client.take(queue)
                envelope = delivery.envelope(schemas = schemas)
                assert envelope.message_id == id and envelope.request_id == request_id
                assert envelope.enqueued_at == 1800000000.123456
                assert delivery.attempt == attempt
                assert delivery.job_step == (7 if id == 'old' else 8)
                assert delivery.message(envelope, schemas = schemas).body == body
                await delivery.ack()
            assert client.take(queue) is None

    asyncio.run(run())


def test_local_workers_share_an_operation_lock_across_database_handles(tmp_path):
    async def run():
        path = tmp_path / "game.sqlite"
        with closing(Database(path)) as owner, closing(Database(path)) as retry:
            waiting = asyncio.Event()
            entered = asyncio.Event()

            async def redeliver():
                waiting.set()
                async with retry.exclusive("move"):
                    entered.set()

            async with owner.exclusive("move"):
                task = asyncio.create_task(redeliver())
                await waiting.wait()
                async with retry.exclusive("different"):
                    with retry.write_transaction() as conn:
                        assert conn.in_transaction
                    assert not entered.is_set()
            await task
            assert entered.is_set()
            assert not path.with_name(path.name + ".operations.lock").exists()
    asyncio.run(run())
