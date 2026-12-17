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
"""One robust connection and confirmed publications per process."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import partial
from typing import Awaitable, Callable, Protocol

import aio_pika

from miai.server.broker.messages import Message, PROBE, MessagePriority, Schemas
from miai.server.broker.events import JobEvents
from miai.server.broker.topology import Credentials, EVENTS, Topology

from miai.server.broker.limits import QueueFull


class BrokerUnavailable(RuntimeError):
    pass


@dataclass(frozen = True)
class Subscription:
    name: str
    cancel: Callable[[], Awaitable[None]]
    close: Callable[[], Awaitable[None]]


class InvalidPublication(ValueError):
    """The message cannot reach this destination. The broker has not accepted it."""


class Publisher(Protocol):
    topology: Topology
    events: JobEvents
    schemas: Schemas

    async def publish(self, queue: str, message: Message, *, priority: MessagePriority) -> None: ...


def publication_fields(client: Publisher, queue: str, message: Message) -> dict:
    """Classify before sending so a later logging failure cannot masquerade as a bad row."""
    if queue not in client.topology.queues:
        raise InvalidPublication(f'Unknown broker queue {queue}.')
    try:
        return {} if message.kind == PROBE else client.events.message_fields(queue, message)
    except (ValueError, KeyError, TypeError) as error:
        raise InvalidPublication(str(error)) from error


class Transport(Publisher, Protocol):
    async def subscribe(self, queue: str, handler: Callable, *, prefetch: int, tag: str,
                        failure: asyncio.Future[Exception]) -> Subscription: ...


class BrokerClient:
    def __init__(self, topology: Topology, credentials: Credentials, *, properties: dict, events: JobEvents, schemas: Schemas) -> None:
        self.topology = topology
        self.events, self.schemas = events, schemas
        self.connection = aio_pika.RobustConnection(aio_pika.connection.make_url(credentials.url, heartbeat = 10), client_properties = properties,
                                                   fail_fast = False, reconnect_interval = 1)
        self.channel: aio_pika.abc.AbstractRobustChannel | None = None
        self.exchanges: dict[str, aio_pika.abc.AbstractRobustExchange] = {}
        self.preparing: asyncio.Task | None = None
        self.closing = False

    @classmethod
    async def open(cls, topology: Topology, credentials: Credentials, *, properties: dict, events: JobEvents, schemas: Schemas) -> BrokerClient:
        """Start the library's reconnect loop; requests use ready's bounded wait."""

        client = cls(topology, credentials, properties = properties, events = events, schemas = schemas)
        client.start()
        return client

    def start(self) -> None:
        if self.preparing is not None or self.closing:
            raise RuntimeError('A broker connection starts once, before closing.')
        self.preparing = asyncio.create_task(self._prepare())
        self.preparing.add_done_callback(self._prepared)

    @staticmethod
    def _prepared(task: asyncio.Task) -> None:
        if not task.cancelled():
            task.exception()  # ready() also propagates it to every waiting caller

    async def _prepare(self) -> None:
        await self.connection.connect(timeout = self.topology.broker.connection_wait_seconds)
        self.channel = await self.connection.channel(publisher_confirms = True, on_return_raises = True)
        for name in sorted({*(queue.exchange for queue in self.topology.queues.values()), EVENTS}):
            self.exchanges[name] = await self.channel.get_exchange(name, ensure = False)

    async def ready(self) -> None:
        if self.closing:
            raise BrokerUnavailable("The broker client is closing.")
        try:
            async with asyncio.timeout(self.topology.broker.connection_wait_seconds):
                await asyncio.shield(self.preparing)
                await self.channel.ready()
        except (aio_pika.exceptions.AMQPException, OSError, asyncio.TimeoutError):
            raise BrokerUnavailable("The loopback broker did not become available within its connection wait.") from None

    async def publish(self, queue: str, message: Message, *, priority: MessagePriority) -> None:
        event_fields = publication_fields(self, queue, message)
        configured = self.topology.queues[queue]
        await self.ready()
        try:
            await self.exchanges[configured.exchange].publish(message.encode(priority = priority), routing_key = queue,
                mandatory = True, timeout = self.topology.broker.connection_wait_seconds)
        except aio_pika.exceptions.PublishError:
            raise InvalidPublication("The declared broker routing binding is missing.") from None
        except aio_pika.exceptions.DeliveryError:
            raise QueueFull(queue, configured.max_length) from None
        except (aio_pika.exceptions.AMQPException, OSError, asyncio.TimeoutError):
            raise BrokerUnavailable("The broker did not confirm the publish.") from None
        if message.kind != PROBE:
            self.events.record(event = "queued", job_id = message.message_id, **event_fields)

    async def subscribe(self, queue: str, handler: Callable, *, prefetch: int, tag: str,
                        failure: asyncio.Future[Exception]) -> Subscription:
        await self.ready()
        channel = await self.connection.channel(publisher_confirms = True)
        try:
            await channel.set_qos(prefetch_count = prefetch)
            source = await channel.get_queue(queue)
            consumer_tag = await source.consume(handler, consumer_tag = tag)
        except BaseException:
            await channel.close()
            raise
        return Subscription(queue, partial(source.cancel, consumer_tag), channel.close)

    async def close(self) -> None:
        self.closing = True
        if self.preparing is not None:
            self.preparing.cancel()
            await asyncio.gather(self.preparing, return_exceptions = True)
        await self.connection.close()
