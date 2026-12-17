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
"""Local request logging uses the same datagram, allow-list and file writer."""

import asyncio
from contextlib import asynccontextmanager, ExitStack
from pathlib import Path
from queue import SimpleQueue
import time
import tomllib
from typing import AsyncIterator

from miai.requests.daemon import disk_free_bytes, RequestLogDaemon, Writer
from miai.requests.record import AddressIds
from miai.requests.sender import RecordSender
from miai.server.revision import ROOT


class LocalSender(RecordSender):
    """Use one in-process reader for datagrams, including on systems without Unix sockets."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.records: SimpleQueue[bytes | None] = SimpleQueue()

    def transmit(self, parts: list[bytes]) -> None:
        self.records.put(b"".join(parts))

    def drain(self, daemon: RequestLogDaemon) -> None:
        while (record := self.records.get()) is not None:
            daemon.ingest(record)
        daemon.checkpoint()


@asynccontextmanager
async def logging_to(root: Path, sender: LocalSender) -> AsyncIterator[None]:
    with (ROOT / 'miai/deploy.toml').open('rb') as stream:
        settings = tomllib.load(stream)['requests']
    with ExitStack() as stack:
        writer = Writer(root, scrub_dirs = (root,), live_files = frozenset(),
                        identifiers = AddressIds(sender.random_bytes(32)), max_bytes = settings['max_bytes'],
                        free_floor = settings['free_disk_bytes'], clock = time.time, free_bytes = disk_free_bytes)
        stack.callback(writer.close)
        daemon = RequestLogDaemon(writer, boot = sender.boot, hosts = {}, clock = time.time)
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(asyncio.to_thread(sender.drain, daemon))
            try:
                yield
            finally:
                sender.records.put(None)
