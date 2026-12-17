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
"""One durable review publisher and status reader for the gateway and table backend."""

from dataclasses import dataclass
from typing import Callable, Iterable

from miai.riichi.edit_requests import edit_id
from miai.riichi.modes import bot_for
from miai.riichi.limits import Allowances, MAX_QUEUED_PER_ADDRESS, Service
from miai.riichi.prepare_inputs import PREPARE_QUEUES, PrepareInputs
from miai.riichi.review_requests import EDITED, PACE, SIMULATION, SIMULATION_PACE, UNREAD_EVENTS, check_analysis_size, recorded_model, review_id, simulation_id
from miai.riichi.review_store import REVIEW_ID, ReviewStore, shown
from miai.server.broker.jobs import JobTable
from miai.server.broker.client import Publisher
from miai.server.broker.liveness import pool_descriptor
from miai.server.broker.messages import Body, Message, MessagePriority, Schemas
from miai.riichi.messages import REVIEW_QUEUE, SIMULATION_QUEUE, EditReview, Kind, PrepareRun, ReviewRun, SimulationRun
from miai.server.broker.limits import QueueFull
import asyncio
import time
from miai.server.errors import PlayerError

NORMAL_PRIORITY_GAP_SECONDS = 60.0  # global minimum gap between normal-priority (script/batched) admissions


class NormalQueueBusy(QueueFull):
    """A normal-priority (script/batched) review refused because the queue is busy or inside its global cooldown."""


@dataclass(frozen = True)
class AddressAdmission:
    ledger: Allowances
    address: str
    game: str
    service: Service
    facts: dict


class BrokerReviews:
    def __init__(self, jobs: JobTable, publisher: Publisher, stores: dict[str, ReviewStore], *, schemas: Schemas,
                 clock: Callable[[], float] = time.time,
                 normal_gap_seconds: float = NORMAL_PRIORITY_GAP_SECONDS,
                 max_queued_per_address: int = MAX_QUEUED_PER_ADDRESS) -> None:
        if max_queued_per_address < 1:
            raise ValueError('max_queued_per_address must be at least 1.')
        self.jobs, self.publisher, self.stores = jobs, publisher, stores
        self.schemas = schemas
        self.clock = clock
        self.normal_gap_seconds = normal_gap_seconds
        self.max_queued_per_address = max_queued_per_address
        self.archives = tuple(dict.fromkeys(stores.values()))
        self.inputs = PrepareInputs(stores['riichi.prepared.v4'], jobs, schemas = schemas)

    def descriptor(self, pool: str, queue: str) -> dict:
        """Consumer readiness and pace can change before the new weights take admissions."""
        state = pool_descriptor(self.jobs, pool, queue)["state"]
        catalog = pool_descriptor(self.jobs, "analysis", queue)
        return dict(state, models = catalog["state"]["models"])

    def simulation_model(self, review: str, mode: str, players: int, models: dict) -> str:
        return models[str(players)][bot_for(players, mode)]

    def table_model(self, request: ReviewRun, pool: dict, header: dict) -> str | None:
        return self.analysis_model(request, pool)

    def analysis_model(self, request: ReviewRun | EditReview, pool: dict) -> str | None:
        models = pool["models"]
        if isinstance(request, EditReview):
            players = len(request.events[1]["scores"])
            return models[str(players)][bot_for(players, request.mode)]
        return recorded_model(request.log, request.mode, models)

    def _payload_store(self, id: str) -> ReviewStore | None:
        for store in self.archives:
            if store.path(id).is_file():
                return store
        return None

    def progress(self, id: str, *, now: float) -> dict:
        if REVIEW_ID.fullmatch(id) is None:
            raise PlayerError('review_not_found', f'No review {id}.')
        row = self.jobs.get(id)
        result = id if row is None or row['result'] is None else row['result']
        if self._payload_store(result) is not None:
            return {'id': id, 'status': 'done'}
        if row is None:
            raise PlayerError('review_not_found', f'No review {id}.')
        if row['state'] == 'done':
            raise FileNotFoundError(f'Completed job {id} has no result {result}.')
        if row['state'] == 'failed':
            failed = dict(id = id, status = 'failed', error = row['error'])
            if row['conflict'] is not None:
                failed['conflict'] = row['conflict']
            return failed
        ahead, remaining = self.jobs.ahead(row, PREPARE_QUEUES, now = now)
        final_start = row['started_at'] if row['queue'] not in PREPARE_QUEUES else None
        if final_start is None:
            elapsed = max(0., now - row['accepted_at'])
            return {'id': id, 'status': 'queued', 'ahead': ahead,
                    'elapsed': round(elapsed, 2), 'estimate': round(elapsed + remaining, 2)}
        estimate = round(row['expected_seconds'], 2)
        return {'id': id, 'status': 'running', 'ahead': ahead,
                'elapsed': round(max(0., now - final_start), 2), 'estimate': estimate}

    def payload(self, id: str, *, now: float) -> dict:
        return self.completed(id, now = now)[1]

    def branch_source(self, id: str, *, now: float) -> dict:
        return self.payload(id, now = now)

    def completed(self, id: str, *, now: float) -> tuple[str, dict]:
        progress = self.progress(id, now = now)
        if progress['status'] != 'done':
            raise PlayerError('review_not_found', f'No finished review {id}.')
        return self._result(id)

    def _result(self, id: str) -> tuple[str, dict]:
        row = self.jobs.get(id)
        result = id if row is None or row['result'] is None else row['result']
        return result, self._payload_store(result).stored(result)

    def reviewer(self, result: str) -> str:
        """Hosted reviews always run on the integrated engine."""
        return 'miai'

    def status(self, id: str, *, now: float) -> dict:
        progress = self.progress(id, now = now)
        if progress["status"] == "done":
            result, payload = self._result(progress["id"])
            progress["reviewer"] = self.reviewer(result)
            progress["review"] = shown(payload)
        return progress

    def _admit_sync(self, id: str, queue: str, kind: Kind, body: Body, *, priority: MessagePriority | AddressAdmission, request_id: str, now: float,
                    mode: str, source: str, client: str | None, seat: int, events: int | None,
                    expected_seconds: float, peer_ids: Iterable[str] = ()) -> int | None:
        if kind == Kind.PREPARE:
            pool_descriptor(self.jobs, 'prepare', queue)
        # Simulation runs directly on its own queue but reserves a slot in the main review class.
        destination = body.target if isinstance(body, PrepareRun) else REVIEW_QUEUE
        store = self.stores[destination]
        with store.locked(), self.inputs.locked():
            current = self.jobs.get(id)
            cached = store.path(id).is_file() or current is not None and current['result'] is not None
            existing = cached or current is not None and current['state'] == 'queued'
            capacity = self.publisher.topology.queues[destination].admission_limit
            message = Message(id, request_id, now, kind, body, schemas = self.schemas)
            retain = kind == Kind.PREPARE and not existing
            if retain:
                self.inputs.write(id, queue, message)
            added = row = None
            admission = priority
            try:
                with self.jobs.database.write_transaction() as conn:
                    if isinstance(admission, AddressAdmission):
                        ledger, address = admission.ledger, admission.address
                        added = ledger.admit_in(conn, address, id, admission.game, admission.service)
                        if admission.service is Service.REVIEW:
                            priority = ledger.review_priority_in(conn, address, client)
                            peer_ids = ledger.review_ids_in(conn, address, exclude = id)
                        else:
                            priority = MessagePriority.NORMAL
                    if not existing:
                        throttled = priority is MessagePriority.NORMAL and destination == REVIEW_QUEUE
                        if (priority is MessagePriority.HIGH and destination == REVIEW_QUEUE and peer_ids
                                and self.jobs.count_queued_in(conn, peer_ids, destination) >= self.max_queued_per_address):
                            raise NormalQueueBusy(destination, capacity)
                        if (throttled and self.normal_gap_seconds > 0
                                and not self.jobs.reserve_normal_in(conn, destination, now, self.normal_gap_seconds)):
                            raise NormalQueueBusy(destination, capacity)
                        try:
                            admitted = self.jobs.admit_in(conn, id, queue, kind.value, accepted_at = now,
                                final_destination = destination, capacity = 1 if throttled else capacity,
                                mode = mode, source = source, client = client, seat = seat, events = events,
                                expected_seconds = expected_seconds)
                        except QueueFull:
                            if throttled:
                                raise NormalQueueBusy(destination, capacity) from None
                            raise
                        if admitted:
                            row = self.jobs.enqueue_in(conn, "analysis", queue, message, priority)
            except (QueueFull, PlayerError):
                if retain:
                    self.inputs.path(id).unlink(missing_ok = True)
                raise
            if added is not None:
                admission.facts["allowance"] = added.record()
            return row

    async def publish(self, id: str, queue: str, kind: Kind, body: Body, *, priority: MessagePriority | AddressAdmission, request_id: str, now: float,
                      mode: str, source: str, client: str | None, seat: int, events: int | None, expected_seconds: float,
                      peer_ids: Iterable[str] = ()) -> dict:
        row = await asyncio.to_thread(
            self._admit_sync, id, queue, kind, body, priority = priority, request_id = request_id, now = now,
            mode = mode, source = source, client = client, seat = seat, events = events,
            expected_seconds = expected_seconds, peer_ids = peer_ids)
        if row is not None:
            await self.jobs.outbox.dispatch(self.publisher, row)
        return await asyncio.to_thread(self.progress, id, now = now)

    async def review(self, body: ReviewRun, queue: str, model: str | None, *, priority: MessagePriority | AddressAdmission, request_id: str, now: float,
                     pace: float, peer_ids: Iterable[str] = ()) -> dict:
        if type(body.log.get('events')) is list:
            check_analysis_size(len(body.log['events']))
        id = review_id(body.log, body.seat, body.mode, model)
        return await self.publish(id, 'riichi.prepare.v4', Kind.PREPARE, PrepareRun(target = queue, request = body), priority = priority,
            request_id = request_id, now = now,
            mode = body.mode, source = body.source, client = body.client, seat = body.seat,
            events = None, expected_seconds = UNREAD_EVENTS * pace, peer_ids = peer_ids)

    async def simulate(self, body: SimulationRun, model: str, *, priority: MessagePriority | AddressAdmission, request_id: str, now: float, pace: float,
                       peer_ids: Iterable[str] = ()) -> dict:
        asked = body.simulate
        check_analysis_size(len(asked.events), multiplier = SIMULATION_PACE)
        id = simulation_id(asked.review, asked.at, asked.deal, asked.belief, model)
        return await self.publish(id, SIMULATION_QUEUE, Kind.SIMULATION, body, priority = priority, request_id = request_id, now = now,
            mode = asked.mode, source = SIMULATION, client = body.client, seat = asked.seat,
            events = len(asked.events), expected_seconds = len(asked.events) * SIMULATION_PACE * pace, peer_ids = peer_ids)

    async def edit(self, body: EditReview, model: str, *, priority: MessagePriority | AddressAdmission, history_belief: str, request_id: str, now: float) -> dict:
        check_analysis_size(len(body.events))
        id = edit_id(body.events, body.names, body.seat, body.east, body.mode, model, history_belief = history_belief)
        return await self.publish(id, 'riichi.prepare.interactive.v5', Kind.PREPARE, PrepareRun(target = 'riichi.prepared.edit.v4', request = body),
            priority = priority, request_id = request_id, now = now,
            mode = body.mode, source = EDITED, client = body.client, seat = body.seat,
            events = len(body.events), expected_seconds = len(body.events) * PACE)
