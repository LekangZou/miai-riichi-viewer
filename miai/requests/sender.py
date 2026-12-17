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
"""One nonblocking datagram per record."""

from __future__ import annotations

from abc import ABC, abstractmethod
import secrets
import json
import socket
import threading
import time
from typing import Callable

from miai.requests.fields import MAX_DATAGRAM
from miai.requests.record import build_job_record


class RecordSender(ABC):
    def __init__(self, *, clock: Callable[[], float] = time.time,
                 random_bytes: Callable[[int], bytes] = secrets.token_bytes) -> None:
        self.clock = clock
        self.random_bytes = random_bytes
        self.boot = self.request_id()
        self.dropped = 0
        # The process's fault occurrences so far, across every recorder sharing this sender: with `boot`, each one's
        # identity (miai/requests/daemon.py fault_identity).
        self.faults_numbered = 0
        self.numbering = threading.Lock()

    @abstractmethod
    def transmit(self, parts: list[bytes]) -> None:
        """Deliver a datagram without waiting for disk."""
        ...

    def fault_number(self) -> int:
        """The next fault occurrence's number in this process."""

        with self.numbering:
            self.faults_numbered += 1
            return self.faults_numbered

    def request_id(self) -> str:
        return f"{self.clock():.3f}-{self.random_bytes(16).hex()}"

    def send(self, record: dict, request: bytes = b"", response: bytes = b"") -> bool:
        header = (json.dumps(dict(record, boot = self.boot, dropped = self.dropped,
                                  request_len = len(request), response_len = len(response)), ensure_ascii = False,
                             separators = (",", ":"), allow_nan = False) + "\n").encode("utf-8")
        if len(header) + len(request) + len(response) > MAX_DATAGRAM:
            self.dropped += 1
            return False
        try:
            self.transmit([header, request, response])
        except OSError:
            self.dropped += 1
            return False
        return True

    def job(self, *, service: str, job_class: str, event: str,
            job_id: str | None = None, message_id: str | None = None, enqueued_at: float | None = None,
            attempt: int | None = None, queue_s: float | None = None, compute_s: float | None = None,
            fault: str | None = None, error_code: str | None = None, unit: str | None = None,
            exit_status: str | None = None, reason: str | None = None, queue: str | None = None,
            budget_s: float | None = None, expected_s: float | None = None, stage: str | None = None,
            destination: str | None = None) -> bool:
        record = build_job_record(service = service, job_class = job_class, event = event, now = self.clock(),
                                  worker = None if event == "worker_crash" else self.boot,
                                  job_id = job_id, message_id = message_id, enqueued_at = enqueued_at,
                                  attempt = attempt, queue_s = queue_s, compute_s = compute_s, fault = fault,
                                  error_code = error_code, unit = unit, exit_status = exit_status, reason = reason,
                                  queue = queue, budget_s = budget_s, expected_s = expected_s, stage = stage, destination = destination)
        return self.send(record)


class RequestLogSender(RecordSender):
    def __init__(self, transport: socket.socket, *, peer: str | None, clock: Callable[[], float] = time.time,
                 random_bytes: Callable[[int], bytes] = secrets.token_bytes) -> None:
        self.peer = peer
        super().__init__(clock = clock, random_bytes = random_bytes)
        self.socket = transport
        self.socket.setblocking(False)

    @classmethod
    def open(cls, path: str, *, clock: Callable[[], float] = time.time,
             random_bytes: Callable[[int], bytes] = secrets.token_bytes) -> RequestLogSender:
        transport = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK)
        try:
            transport.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
            return cls(transport, peer = path, clock = clock, random_bytes = random_bytes)
        except BaseException:
            transport.close()
            raise

    def transmit(self, parts: list[bytes]) -> None:
        self.socket.sendmsg(parts, [], socket.MSG_DONTWAIT, self.peer)

    def close(self) -> None:
        self.socket.close()
