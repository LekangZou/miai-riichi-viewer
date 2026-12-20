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
"""Record local request metadata. Only Action API statistics need bodies."""

from __future__ import annotations

import time

from miai.requests.record import SCHEMA
from miai.requests.sender import RequestLogSender

REQUEST_CAP = 1024 * 1024
RESPONSE_CAP = 65536


def route_name(scope: dict) -> str:
    route = scope.get("route")
    return route.path if route is not None else "<unmatched>"


def scope_facts(scope: dict) -> dict:
    return scope.setdefault("state", {}).setdefault("request_log", {})


def facts(request) -> dict:
    """Server-owned facts of this request or socket, collected in its ASGI scope."""

    return scope_facts(request.scope)


class RequestLogMiddleware:
    def __init__(self, app, *, service: str, sender: RequestLogSender, monotonic = time.monotonic) -> None:
        self.app, self.service, self.sender, self.monotonic = app, service, sender, monotonic

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        noted = scope_facts(scope)
        request_id = noted["request_id"] = self.sender.request_id()
        started = self.monotonic()
        if scope["type"] == "websocket":
            await self._websocket(scope, receive, send, noted, request_id, started)
            return
        action = scope["method"] == "POST" and scope["path"] in self.sender.query_routes
        status = None
        request_body, response_body = bytearray(), bytearray()
        request_bytes = response_bytes = 0

        async def receiving():
            nonlocal request_bytes
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                request_bytes += len(body)
                if request_bytes <= REQUEST_CAP:
                    request_body.extend(body)
            return message

        async def sending(message):
            nonlocal status, response_bytes
            if message["type"] == "http.response.start":
                status = message["status"]
                message = dict(message, headers = [(key, value) for key, value in message.get("headers", [])
                                                   if key.lower() != b"x-request-id"] + [(b"x-request-id", request_id.encode("ascii"))])
            elif action and message["type"] == "http.response.body":
                body = message.get("body", b"")
                response_bytes += len(body)
                if response_bytes <= RESPONSE_CAP:
                    response_body.extend(body)
            await send(message)

        try:
            await self.app(scope, receiving if action else receive, sending)
        finally:
            record = dict(v = SCHEMA, t = round(self.sender.clock(), 3), kind = "app", service = self.service,
                          request_id = request_id, method = scope["method"], route = route_name(scope), status = status,
                          handler_s = round(self.monotonic() - started, 6))
            for key in ("fault", "refused", "query_count"):
                if key in noted:
                    record[key] = noted[key]
            if action and status == 200 and request_bytes <= REQUEST_CAP and response_bytes <= RESPONSE_CAP:
                self.sender.send(record, bytes(request_body), bytes(response_body))
            else:
                self.sender.send(record)

    async def _websocket(self, scope, receive, send, noted, request_id, started) -> None:
        counts = dict(messages_in = 0, messages_out = 0)
        close_code, closed_by, opened = 1006, "server", False

        def emit(event):
            record = dict(v = SCHEMA, t = round(self.sender.clock(), 3), kind = "ws", service = self.service,
                          request_id = request_id, method = "WS", route = route_name(scope), event = event,
                          duration_s = round(self.monotonic() - started, 6), close_code = close_code, closed_by = closed_by, **counts)
            if "error_code" in noted:
                record["error_code"] = noted["error_code"]
            self.sender.send(record)

        async def receiving():
            nonlocal close_code, closed_by
            message = await receive()
            if message["type"] == "websocket.receive":
                counts["messages_in"] += 1
            elif message["type"] == "websocket.disconnect":
                close_code, closed_by = message.get("code", 1000), "client"
            return message

        async def sending(message):
            nonlocal close_code, closed_by, opened
            if noted.get("accepted") and not opened:
                opened = True
                emit("open")
            if message["type"] == "websocket.send":
                counts["messages_out"] += 1
            elif message["type"] == "websocket.close":
                close_code, closed_by = message.get("code", 1000), "server"
            await send(message)

        try:
            await self.app(scope, receiving, sending)
        finally:
            if not opened:
                emit("refused")
            emit("close")
