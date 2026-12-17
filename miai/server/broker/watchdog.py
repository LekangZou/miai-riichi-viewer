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
"""One deadline owner for threaded pool callbacks; see miai/README.md's job contract."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import os
import time
from typing import Callable

from miai.server.broker.compute_time import ComputeTime, current
from miai.server.broker.jobs import JobTable, Stage
from miai.server.broker.messages import PROBE

WATCHDOG_EXIT = 75
ATTRIBUTION_WAIT_SECONDS = .1
LOGGER = logging.getLogger(__name__)


class Watchdog:
    def __init__(self, jobs: JobTable | None, worker: str, events, *, terminate: Callable[[int], None] = os._exit,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.jobs, self.worker, self.events = jobs, worker, events
        self.terminate, self.clock = terminate, clock

    @asynccontextmanager
    async def computing(self, queue: str, envelope, *, stage: Stage | None, durable: bool, floor: float,
                        source: Callable[[], str | None], expected_seconds: float):
        compute = ComputeTime(self.clock, self.clock())
        task = asyncio.create_task(self.monitor(queue, envelope, stage = stage,
            durable = durable, floor = floor, source = source, compute = compute, expected_seconds = expected_seconds))
        token = current.set(compute)
        try:
            yield
        finally:
            current.reset(token)
            task.cancel()
            await asyncio.gather(task, return_exceptions = True)

    async def monitor(self, queue: str, envelope, *, stage, durable, floor, source,
                      compute: ComputeTime, expected_seconds: float) -> None:
        if durable and self.jobs is None:
            raise TypeError('A durable watchdog requires its job table.')
        async def refresh() -> None:
            nonlocal expected_seconds
            while True:
                await asyncio.sleep(1.)
                row = await asyncio.to_thread(self.jobs.get, envelope.message_id)
                # After the first external call the displayed ETA includes network
                # time. It must never extend the local computation budget.
                if compute.external:
                    return
                if row is not None and stage.matches(row) and row['state'] == 'queued':
                    expected_seconds = row['expected_seconds']
        reader = asyncio.create_task(refresh()) if durable else None
        try:
            while True:
                await asyncio.sleep(.05)
                if reader is not None and reader.done():
                    # A failed state reader is a framework failure, not an
                    # unbounded callback after silently losing its deadline.
                    try:
                        reader.result()
                        reader = None
                    except Exception:
                        LOGGER.exception('Worker watchdog estimate read failed')
                        self.terminate(1)
                        raise
                id = envelope.message_id
                budget = max(floor, 4 * expected_seconds)
                elapsed = compute.elapsed()
                if elapsed < budget:
                    continue
                acquired = False
                try:
                    if durable:
                        acquired = self.jobs.transitions.acquire(timeout = ATTRIBUTION_WAIT_SECONDS)
                        if not acquired:
                            raise TimeoutError('Watchdog attribution could not acquire the job transition lock.')
                        attributed = self.jobs.stage_failure(envelope, stage, timeout = ATTRIBUTION_WAIT_SECONDS)
                    else:
                        attributed = True
                    if attributed:
                        if envelope.kind == PROBE:
                            service, classification = 'broker', 'queue'
                            fields = {}
                        else:
                            service, classification = self.events.classify(queue, envelope.kind, source())
                            fields = dict(stage = self.events.schemas.definition(envelope.kind).stage)
                        LOGGER.error('Worker watchdog: job=%s queue=%s elapsed=%s budget=%s expected=%s',
                            id, queue, elapsed, budget, expected_seconds)
                        self.events.record(service = service, job_class = classification, event = 'watchdog', job_id = id,
                            message_id = envelope.message_id, queue = queue,
                            compute_s = elapsed, budget_s = budget, expected_s = expected_seconds, **fields)
                except Exception:
                    LOGGER.exception('Worker watchdog attribution failed: job=%s queue=%s', id, queue)
                finally:
                    try:
                        if acquired:
                            self.jobs.transitions.release()
                    finally:
                        self.terminate(WATCHDOG_EXIT)
                raise RuntimeError('The process terminator returned after a watchdog timeout.')
        finally:
            if reader is not None:
                reader.cancel()
                await asyncio.gather(reader, return_exceptions = True)
