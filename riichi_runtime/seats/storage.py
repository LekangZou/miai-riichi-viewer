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
"""Atomic source state and independently droppable derived byte caches."""

from contextlib import contextmanager
from dataclasses import dataclass
from itertools import count
import math
from threading import RLock
import time

from .decision import CorruptSeat, SeatConflict, SnapshotTooLarge, UnknownSeat
from .format import (RECENT_REQUESTS, UINT64_MAX, digest, encoded,
                     envelope, is_hex_id, read_envelope, receipt)
from .bytes import MemoryBytes
from .layout import (cache_layout_data)

HEAD_FIELDS = {"schema", "seat_id", "incarnation", "generation", "bounds", "image",
               "snapshot_sha256", "answer", "recent_ids", "last_used"}
CACHE_FILES = ("ring", "logits", "CACHE", "CACHE.next")
CATALOG_LOCK = ".catalog.lock"
_STAGING_IDS = count()


@dataclass(frozen = True)
class StoredSeat:
    seat_id: str
    last_used: float
    cached: bool  # derived cache bytes are held now: what a caller's cache policy counts and drops


@dataclass(frozen = True)
class CachedPrefix:
    key: str
    event_count: int
    position: int
    logits: bytes


def sha_text(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def cache_declaration(prefix, layout):
    if not sha_text(prefix.key) or any(type(n) is not int or not 0 <= n <= UINT64_MAX for n in (prefix.event_count, prefix.position)) or not prefix.position:
        raise ValueError("Invalid derived-cache prefix.")
    return dict(schema = 1, layout = cache_layout_data(layout), key = prefix.key, event_count = prefix.event_count,
                position = prefix.position, logits_sha256 = digest(prefix.logits))


def seat_name(seat_id):
    if not is_hex_id(seat_id):
        raise SeatConflict("A seat id is exactly 32 lowercase hexadecimal characters.")
    return seat_id


def check_payloads(layout, snapshot, answer):
    if type(snapshot) is not bytes or not snapshot:
        raise CorruptSeat("A snapshot is nonempty typed bytes.")
    if len(snapshot) > layout.snapshot_bytes:
        raise SnapshotTooLarge("Snapshot exceeds its typed storage region.")
    receipt(answer)
    if len(encoded(answer["action"])) > layout.action_bytes:
        raise CorruptSeat("Action exceeds its typed storage region.")


def checked_generation(generation):
    if type(generation) is not int or not 0 <= generation < UINT64_MAX:
        raise CorruptSeat("Seat generation exceeds its uint64 bound.")


def checked_idle(idle_seconds):
    if type(idle_seconds) not in (int, float) or not math.isfinite(idle_seconds) or idle_seconds < 0:
        raise ValueError("Idle seconds must be finite and nonnegative.")


class CacheBytes(MemoryBytes):
    """Invalidate the derived descriptor before any overwrite."""

    def __init__(self, layout, owner):
        super().__init__(layout)
        self.owner = owner

    def claim(self, slot):
        if not self.owner.invalidated:
            self.owner.invalidate()
        return super().claim(slot)

    def reset(self):
        if not self.owner.invalidated:
            self.owner.invalidate()
        super().reset()


class MemoryCache:
    def __init__(self, record, layout):
        self.record, self.layout = record, layout
        self.held = record.buffer is not None  # the seat held a buffer when this operation took its lock
        if record.cache_layout != layout:
            record.buffer, record.prefix, record.cache_layout = None, None, layout
        self.prefix, self.invalidated = record.prefix, False
        if self.prefix is not None and (record.buffer is None or record.buffer.position != self.prefix.position or len(self.prefix.logits) != self.layout.logits_bytes):
            self.prefix = None
        if record.buffer is not None:
            record.buffer.owner = self

    @property
    def history(self):
        if self.record.buffer is None:
            self.record.buffer = CacheBytes(self.layout.history, self)
            if not self.held:
                self.record.storage.caches_made += 1
                self.held = True
        return self.record.buffer

    def clear(self):
        if not self.invalidated:
            self.invalidate()
        self.history.reset()

    def invalidate(self):
        self.record.prefix, self.prefix, self.invalidated = None, None, True

    def publish(self, prefix):
        cache_declaration(prefix, self.layout)
        if len(prefix.logits) != self.layout.logits_bytes or self.history.position != prefix.position:
            raise ValueError("Cache bytes differ from their declared prefix.")
        self.record.prefix = prefix
        self.prefix, self.invalidated = prefix, False

    def __enter__(self):
        return self

    def __exit__(self, *error):
        if error[0] is not None:
            self.invalidate()
            if self.record.buffer is not None:
                self.record.buffer.position = 0
        if self.record.buffer is not None:
            self.record.buffer.owner = None


class MemoryRecord:
    def __init__(self, bounds, storage):
        self.lock, self.bounds, self.storage = RLock(), bounds, storage
        self.snapshot, self.answer = b"", None
        self.recent_ids, self.generation, self.last_used = [], 0, time.time()
        self.buffer, self.prefix, self.cache_layout = None, None, None

    def cache(self, *, layout):
        return MemoryCache(self, layout)

    def publish(self, snapshot, *, answer):
        check_payloads(self.bounds, snapshot, answer)
        checked_generation(self.generation)
        answer = receipt(read_envelope(envelope(answer)))
        if self.answer is None or self.answer["request_id"] != answer["request_id"]:
            self.recent_ids = (self.recent_ids + [answer["request_id"]])[-RECENT_REQUESTS:]
        self.snapshot, self.answer = snapshot, answer
        self.generation += 1
        self.last_used = time.time()


class MemoryStorage:
    def __init__(self):
        self.lock, self.seats = RLock(), {}
        self.caches_made = 0  # cache buffers this object made for seats that held none when the operation began

    @contextmanager
    def start(self, seat_id, *, layout):
        seat_name(seat_id)
        while True:
            with self.lock:
                if seat_id not in self.seats:
                    self.seats[seat_id] = MemoryRecord(layout.bounds, self)
                record = self.seats[seat_id]
            with record.lock:
                with self.lock:
                    current = self.seats.get(seat_id) is record
                if not current:
                    continue
                if record.bounds != layout.bounds:
                    raise SeatConflict("Stored authoritative bounds differ from the game format.")
                try:
                    yield record
                except BaseException:
                    if record.generation == 0:
                        with self.lock:
                            del self.seats[seat_id]
                    raise
                return

    @contextmanager
    def acquire(self, seat_id):
        seat_name(seat_id)
        while True:
            with self.lock:
                try:
                    record = self.seats[seat_id]
                except KeyError:
                    raise UnknownSeat(seat_id) from None
            with record.lock:
                with self.lock:
                    current = self.seats.get(seat_id) is record
                if current:
                    yield record
                    return

    def list(self) -> list[StoredSeat]:
        with self.lock:
            return [StoredSeat(key, record.last_used, record.buffer is not None or record.prefix is not None)
                    for key, record in self.seats.items()]

    def contains(self, seat_id: str) -> bool:
        seat_name(seat_id)
        with self.lock:
            return seat_id in self.seats

    def cached(self, seat_id) -> bool:
        seat_name(seat_id)
        with self.lock:
            record = self.seats.get(seat_id)
            return record is not None and (record.buffer is not None or record.prefix is not None)

    def evict_cache(self, seat_id: str) -> bool:
        return self.drop_cache(seat_id)

    def evict_available(self, seat_id: str) -> bool:
        seat_name(seat_id)
        with self.lock:
            record = self.seats.get(seat_id)
            if record is None or not record.lock.acquire(blocking = False):
                return False
            try:
                return self.drop_cache(seat_id)
            finally:
                record.lock.release()

    def drop_cache(self, seat_id) -> bool:
        try:
            with self.acquire(seat_id) as record:
                present = record.buffer is not None or record.prefix is not None
                record.buffer, record.prefix = None, None
                return present
        except UnknownSeat:
            return False

    def drop_cache_if_idle(self, seat_id, idle_seconds) -> bool:
        checked_idle(idle_seconds)
        try:
            with self.acquire(seat_id) as record:
                if time.time() - record.last_used < idle_seconds:
                    return False
                present = record.buffer is not None or record.prefix is not None
                record.buffer, record.prefix = None, None
                return present
        except UnknownSeat:
            return False

    def remove(self, seat_id):
        try:
            with self.acquire(seat_id):
                with self.lock:
                    del self.seats[seat_id]
        except UnknownSeat:
            return

    def close_if_idle(self, seat_id, idle_seconds) -> bool:
        checked_idle(idle_seconds)
        try:
            with self.acquire(seat_id) as record:
                if time.time() - record.last_used < idle_seconds:
                    return False
                with self.lock:
                    del self.seats[seat_id]
                return True
        except UnknownSeat:
            return False

    def remove_stale_staging(self, older_than_seconds) -> int:
        checked_idle(older_than_seconds)
        return 0
