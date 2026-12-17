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
"""Durable pool admission descriptors and consumer-proven worker liveness."""

import time
from typing import Callable, Protocol

from miai.server.broker.client import BrokerUnavailable
from miai.server.broker.jobs import JobTable


class ManagementAPI(Protocol):
    vhost: str

    def request(self, method: str, path: str, *, timeout: float | None = None): ...


def pool_descriptor(jobs: JobTable, pool: str, queue: str) -> dict:
    """Admission needs a durable contract; warm consumers are a separate fact."""

    row = jobs.pool_descriptor(pool)
    if row is None:
        raise BrokerUnavailable(f"Pool {pool} has no prepared admission descriptor.")
    if queue not in row['state']['queues']:
        raise ValueError(f"Pool {pool}'s admission descriptor has no queue {queue}.")
    return row


class LivePools:
    def __init__(self, jobs: JobTable, management: ManagementAPI, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.jobs, self.management, self.clock = jobs, management, clock
        self.consumers: set[tuple[str, str]] = set()
        self.read_at: float | None = None

    def current(self, pool: str, queue: str) -> dict:
        now = self.clock()
        if self.read_at is None or now - self.read_at >= 2:
            try:
                consumers = self.management.request("GET", f"consumers/{self.management.vhost}")
            except RuntimeError:
                raise BrokerUnavailable("The broker could not establish a live worker identity.") from None
            self.consumers = {(row["queue"]["name"], row["consumer_tag"]) for row in consumers}
            self.read_at = now
        live = [row for row in self.jobs.pools(pool) if (queue, f"{pool}:{row['worker']}") in self.consumers]
        if not live:
            raise BrokerUnavailable(f"Queue {queue} has no warm consumer.")
        return max(live, key = lambda row: (row["started_at"], row["worker"]))
