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
"""Offline delivery in one process. Only wake-ups live in memory."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Callable

import aio_pika

from miai.server.broker.client import Subscription, publication_fields
from miai.server.broker.events import JobEvents
from miai.server.broker.messages import Message, MessagePriority, PROBE, Schemas
from miai.server.broker.topology import Topology
from miai.server.database import Database


class LocalDelivery:
    content_type = 'application/json'
    delivery_mode = aio_pika.DeliveryMode.PERSISTENT

    def __init__(self, db: Database, row: sqlite3.Row):
        self.db, self.id = db, row['id']
        self.message_id, self.priority, self.body = row['message_id'], row['priority'], row['body']
        self.headers = json.loads(row['headers'])
        self.headers['x-delivery-count'] = row['deliveries'] - 1
        self.correlation_id = self.headers['request_id']
        self.settled = False

    def remove(self) -> None:
        with self.db.write_transaction() as conn:
            conn.execute('DELETE FROM local_deliveries WHERE id = ?', (self.id,))

    async def ack(self) -> None:
        await self.reject(requeue = False)

    async def reject(self, *, requeue: bool) -> None:
        if not requeue:
            await asyncio.to_thread(self.remove)
        self.settled = True

    async def nack(self, *, requeue: bool) -> None:
        await self.reject(requeue = requeue)


class LocalClient:
    """One reader per queue. A row survives every exit before acknowledgement.

    The process owns the data directory exclusively. Readers take one message
    at a time so that losing the process cannot strand a prefetch reservation.
    """

    def __init__(self, db: Database, topology: Topology, *, events: JobEvents, schemas: Schemas):
        self.db, self.topology, self.events, self.schemas = db, topology, events, schemas
        self.wake = {name: asyncio.Event() for name in topology.queues}
        self.readers: set[str] = set()
        with db.write_transaction() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS local_deliveries (
                id INTEGER PRIMARY KEY,
                queue TEXT NOT NULL,
                message_id TEXT NOT NULL,
                headers TEXT NOT NULL,
                body BLOB NOT NULL,
                priority INTEGER NOT NULL,
                deliveries INTEGER NOT NULL DEFAULT 0
            )''')
            conn.execute('''CREATE INDEX IF NOT EXISTS local_delivery_order
                            ON local_deliveries(queue, priority DESC, id)''')

    def enqueue(self, queue: str, encoded: aio_pika.Message) -> None:
        with self.db.write_transaction() as conn:
            conn.execute('''INSERT INTO local_deliveries (queue, message_id, headers, body, priority)
                            VALUES (?, ?, ?, ?, ?)''',
                         (queue, encoded.message_id, json.dumps(encoded.headers), encoded.body, encoded.priority))

    async def publish(self, queue: str, message: Message, *, priority: MessagePriority) -> None:
        fields = publication_fields(self, queue, message)
        wake = self.wake[queue]
        await asyncio.to_thread(self.enqueue, queue, message.encode(priority = priority))
        wake.set()
        if message.kind != PROBE:
            self.events.record(event = 'queued', job_id = message.message_id, **fields)

    def take(self, queue: str) -> LocalDelivery | None:
        with self.db.write_transaction() as conn:
            row = conn.execute('''UPDATE local_deliveries SET deliveries = deliveries + 1
                                  WHERE id = (SELECT id FROM local_deliveries WHERE queue = ?
                                              ORDER BY priority DESC, id LIMIT 1) RETURNING *''', (queue,)).fetchone()
        return None if row is None else LocalDelivery(self.db, row)

    async def subscribe(self, queue: str, handler: Callable, *, prefetch: int, tag: str,
                        failure: asyncio.Future[Exception]) -> Subscription:
        wake = self.wake[queue]
        if queue in self.readers:
            raise RuntimeError(f"Local queue {queue} already has a reader.")
        self.readers.add(queue)
        stopping = False

        async def consume() -> None:
            try:
                while not stopping:
                    wake.clear()
                    incoming = await asyncio.to_thread(self.take, queue)
                    if incoming is None:
                        await wake.wait()
                    else:
                        await handler(incoming)
                        if not incoming.settled:
                            raise RuntimeError(f"Unsettled delivery on {queue}.")
            except Exception as error:
                if not failure.done():
                    failure.set_result(error)
            finally:
                self.readers.remove(queue)

        reader = asyncio.create_task(consume(), name = f'{tag}:{queue}')

        async def cancel() -> None:
            nonlocal stopping
            stopping = True
            wake.set()

        async def close() -> None:
            await reader

        return Subscription(queue, cancel, close)
