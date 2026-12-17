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
"""Minimal room-update notification bus over RabbitMQ's ``events`` topic exchange.

Notifications carry only ``{"code": ..., "seq": ...}`` or ``{"code": ..., "gone": true}``;
private seat views never travel over RabbitMQ and are always read from SQLite by the
authenticated gateway socket.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
import json
import logging
import time
from typing import Awaitable, Callable, Protocol

import aio_pika

from miai.server.broker.client import BrokerClient, BrokerUnavailable
from miai.server.broker.topology import EVENTS
from miai.server.broker.messages import Message, MessagePriority
from miai.server.room_store import RoomStore
from miai.server.seats.messages import Resume

log = logging.getLogger("miai.server.room_bus")


@dataclass(frozen = True)
class RoomEvent:
    code: str
    seq: int = 0
    gone: bool = False


EventCallback = Callable[[RoomEvent], Awaitable[None]]
ReconnectCallback = Callable[[], Awaitable[None]]


class Subscription(Protocol):
    async def close(self) -> None: ...


ClockDelivery = Callable[[Resume], Awaitable[None]]


class RoomBus(Protocol):
    async def dispatch(self, store: RoomStore, output: int, deliver: ClockDelivery) -> None: ...

    async def publish(self, game: str, code: str, seq: int = 0, *, gone: bool = False) -> None: ...

    async def subscribe(
        self,
        game: str,
        on_event: EventCallback,
        *,
        on_reconnect: ReconnectCallback | None = None,
    ) -> Subscription: ...


def routing_key(game: str, code: str) -> str:
    return f"room.{game}.{code}"


def encode_room_event(code: str, seq: int = 0, *, gone: bool = False) -> bytes:
    if not code or type(code) is not str:
        raise ValueError("Room notifications require a non-empty room code.")
    if gone:
        payload = {"code": code, "gone": True}
    else:
        if type(seq) is not int or seq < 0:
            raise ValueError("Room notifications require a non-negative integer seq.")
        payload = {"code": code, "seq": seq}
    return json.dumps(payload, ensure_ascii = False, separators = (",", ":")).encode("utf-8")


def decode_room_event(body: bytes) -> RoomEvent:
    raw = json.loads(body)
    if not isinstance(raw, dict):
        raise ValueError("Room notification payload must be an object.")
    code = raw.get("code")
    if not code or type(code) is not str:
        raise ValueError("Room notification missing valid code.")
    gone = raw.get("gone", False)
    if gone is True:
        return RoomEvent(code = code, seq = 0, gone = True)
    if gone is not False:
        raise ValueError("Room notification gone flag must be a boolean.")
    seq = raw.get("seq")
    if type(seq) is not int or seq < 0:
        raise ValueError("Room notification missing non-negative integer seq.")
    return RoomEvent(code = code, seq = seq, gone = False)


class _BrokerSubscription:
    def __init__(
        self,
        channel: aio_pika.abc.AbstractRobustChannel,
        queue: aio_pika.abc.AbstractRobustQueue,
        consumer_tag: str,
        reopen_handler: Callable[[aio_pika.abc.AbstractRobustChannel], Awaitable[None]] | None,
    ) -> None:
        self._channel = channel
        self._queue = queue
        self._consumer_tag = consumer_tag
        self._reopen_handler = reopen_handler
        self._closed = False

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._reopen_handler is not None:
            try:
                self._channel.reopen_callbacks.remove(self._reopen_handler)
            except Exception:
                pass
        try:
            await self._queue.cancel(self._consumer_tag)
        except Exception:
            pass
        try:
            await self._channel.close()
        except Exception:
            pass


class BrokerRoomBus:
    """RabbitMQ topic-exchange room bus backed by an existing :class:`BrokerClient`."""

    def __init__(self, client: BrokerClient) -> None:
        self.client = client
        self._pending: dict[tuple[str, str], RoomEvent] = {}
        self._reopen_channel: aio_pika.abc.AbstractRobustChannel | None = None

    async def dispatch(self, store: RoomStore, output: int, deliver: ClockDelivery) -> None:
        """The durable table consumer receives the continuation."""
        await store.commands.outbox.dispatch(self.client, output)

    def _register_flush(self) -> None:
        channel = self.client.channel
        if channel is None or channel is self._reopen_channel:
            return
        self._reopen_channel = channel
        channel.reopen_callbacks.add(self._on_publish_channel_reopen)

    async def _on_publish_channel_reopen(self, _channel: aio_pika.abc.AbstractRobustChannel) -> None:
        await self.flush_pending()

    async def flush_pending(self) -> None:
        """Retry notifications whose earlier publish failed while the publisher's broker channel was down."""
        for (game, code), event in list(self._pending.items()):
            await self.publish(game, code, event.seq, gone = event.gone)

    async def publish(self, game: str, code: str, seq: int = 0, *, gone: bool = False) -> None:
        body = encode_room_event(code, seq, gone = gone)
        event = RoomEvent(code = code, seq = seq, gone = gone)
        key = (game, code)
        try:
            await self.client.ready()
            self._register_flush()
            exchange = self.client.exchanges[EVENTS]
            message = aio_pika.Message(
                body = body,
                content_type = "application/json",
                delivery_mode = aio_pika.DeliveryMode.NOT_PERSISTENT,
            )
            await exchange.publish(
                message,
                routing_key = routing_key(game, code),
                mandatory = False,
                timeout = self.client.topology.broker.connection_wait_seconds,
            )
        except (BrokerUnavailable, aio_pika.exceptions.AMQPException, OSError, asyncio.TimeoutError) as error:
            # Keep the latest missed notification so it flushes on channel reopen or next healthy publish;
            # connected gateways also check SQLite on every heartbeat ping so a player is never stranded.
            self._register_flush()
            prev = self._pending.get(key)
            if prev is None or event.gone or (not prev.gone and event.seq >= prev.seq):
                self._pending[key] = event
            log.warning("Could not publish room notification %s (%s: %s).", routing_key(game, code), type(error).__name__, error)
        else:
            prev = self._pending.get(key)
            if prev is not None and (event.gone or (not prev.gone and event.seq >= prev.seq)):
                self._pending.pop(key, None)
            if self._pending:
                for (other_game, other_code), pending_event in list(self._pending.items()):
                    if (other_game, other_code) == key:
                        continue
                    try:
                        await exchange.publish(
                            aio_pika.Message(
                                body = encode_room_event(other_code, pending_event.seq, gone = pending_event.gone),
                                content_type = "application/json",
                                delivery_mode = aio_pika.DeliveryMode.NOT_PERSISTENT,
                            ),
                            routing_key = routing_key(other_game, other_code),
                            mandatory = False,
                            timeout = self.client.topology.broker.connection_wait_seconds,
                        )
                    except (BrokerUnavailable, aio_pika.exceptions.AMQPException, OSError, asyncio.TimeoutError):
                        break
                    else:
                        if self._pending.get((other_game, other_code)) == pending_event:
                            self._pending.pop((other_game, other_code), None)

    async def subscribe(
        self,
        game: str,
        on_event: EventCallback,
        *,
        on_reconnect: ReconnectCallback | None = None,
    ) -> Subscription:
        await self.client.ready()
        channel = await self.client.connection.channel()
        queue = await channel.declare_queue(name = "", exclusive = True, auto_delete = True, durable = False)
        await queue.bind(EVENTS, routing_key = f"room.{game}.*")

        async def _consume(incoming: aio_pika.abc.AbstractIncomingMessage) -> None:
            try:
                event = decode_room_event(incoming.body)
            except ValueError as error:
                log.warning("Ignoring malformed room notification on %s: %s", game, error)
                return
            try:
                await on_event(event)
            except Exception:  # noqa: BLE001 — one notification error must not stop the consumer
                log.exception("Room notification handler failed for %s/%s.", game, event.code)

        tag = await queue.consume(_consume, no_ack = True)

        reopen_handler: Callable[[aio_pika.abc.AbstractRobustChannel], Awaitable[None]] | None = None
        if on_reconnect is not None:
            async def _reopened(_channel: aio_pika.abc.AbstractRobustChannel) -> None:
                try:
                    await on_reconnect()
                except Exception:  # noqa: BLE001
                    log.exception("Room bus reconnect resync failed for %s.", game)

            reopen_handler = _reopened
            channel.reopen_callbacks.add(reopen_handler)

        return _BrokerSubscription(channel, queue, tag, reopen_handler)


class _MemorySubscription:
    def __init__(self, cleanup: Callable[[], None]) -> None:
        self._cleanup = cleanup
        self._closed = False

    async def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._cleanup()


class InProcessNotifications:
    """The gateway subscribes in the same event loop as its local table worker."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[tuple[EventCallback, ReconnectCallback | None]]] = defaultdict(list)

    async def publish(self, game: str, code: str, seq: int = 0, *, gone: bool = False) -> None:
        raw = encode_room_event(code, seq, gone = gone)
        event = decode_room_event(raw)
        for on_event, _ in list(self._subscribers.get(game, ())):
            await on_event(event)

    async def subscribe(
        self,
        game: str,
        on_event: EventCallback,
        *,
        on_reconnect: ReconnectCallback | None = None,
    ) -> Subscription:
        entry = (on_event, on_reconnect)
        self._subscribers[game].append(entry)

        def _cleanup() -> None:
            entries = self._subscribers.get(game)
            if entries and entry in entries:
                entries.remove(entry)

        return _MemorySubscription(_cleanup)


class MemoryRoomBus(InProcessNotifications):
    """Test recorder with directly delivered clocks."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[tuple[str, bytes]] = []

    async def publish(self, game: str, code: str, seq: int = 0, *, gone: bool = False) -> None:
        self.published.append((routing_key(game, code), encode_room_event(code, seq, gone = gone)))
        await super().publish(game, code, seq, gone = gone)

    async def dispatch(self, store: RoomStore, output: int, deliver: ClockDelivery) -> None:
        """In-process tests exercise the durable timer and its exact delivery."""
        class Local:
            schemas = store.clock_schemas

            async def publish(self, queue: str, message: Message, *, priority: MessagePriority) -> None:
                await deliver(message.body)

        outbox = store.commands.outbox
        row = await asyncio.to_thread(outbox.load, output)
        if row is not None:
            await asyncio.sleep(max(0., row["due_at"] - time.time()))
            await outbox.dispatch(Local(), output)

    async def simulate_reconnect(self, game: str) -> None:
        for _, on_reconnect in list(self._subscribers.get(game, ())):
            if on_reconnect is not None:
                await on_reconnect()


__all__ = [
    "BrokerRoomBus",
    "EventCallback",
    "InProcessNotifications",
    "MemoryRoomBus",
    "ReconnectCallback",
    "RoomBus",
    "RoomEvent",
    "Subscription",
    "decode_room_event",
    "encode_room_event",
    "routing_key",
]
