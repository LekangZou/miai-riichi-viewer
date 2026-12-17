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
"""Seat capacity, admission control, and tmpfs storage opening for compiled seat workers.

A seat is two things of very different weight. Its state (settings, the hand's source events, the newest answer) is
the game: small, and never dropped while the seat lives. Its KV cache is derived from that state: large, and only
worth holding while the seat is being played. So the two are counted apart. Every seat is counted by its state alone,
and the caches are a pool of ``cache_seats`` that the seats in play share: a seat with no cache takes a free one, and
when none is free the stalest cache gives up its slot. Evicted internal rings remain on disk for the next
decision. A lost prefix can always be rebuilt from the recorded hand.

The internal reserve protects live tables, bots and Tenhou rooms from Action API starts.
Games with table reservations can borrow unused Action rings and trade their own hot rings for more state.
An Action caller can reclaim a borrowed ring or reuse a rested Action ring. An internal
caller keeps the Action share available and can always run in its process's scratch space.
Pools without table reservations give internal calls first choice of all hot rings.

A cache is a sparse file written through a mapping: on a tmpfs that is full the write kills the process, so the
pool must fit before writing. Each process in both generations has room for a call's state and cache even during
simultaneous starts. A new state reduces the number of caches that can persist. The worker returns any excess
after the call, including a temporary cache used when the persistent pool is empty.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from miai.server.seats.messages import SeatCapacityRefusal

CACHE_IDLE_SECONDS = 120
CACHE_HOLD_SECONDS = 20  # an external seat's cache is its own this long after its last use
IDLE_SECONDS = 300
GC_SECONDS = 60
ORIGINS = ("external", "internal")
# File-backed pools open all three catalogs. Only local deadline actors use timed.
# Both internal classes belong to the same state budget and public counts.
EVICTION_ORDER = {"external": 0, "internal": 1, "timed": 2}
# What the Action API's page says of a player's seat, for every game.
PLAYER_DESCRIPTION = (
    "A player key names one seat across games and server restarts. Taking a key reserves nothing. "
    "A query may return HTTP 429: at a game's start when every seat is taken, and at any query when more players are "
    "in play than the service holds model caches for. The input was not taken; send the same input again after the "
    f"Retry-After seconds. A player in play keeps its cache; one that rests {CACHE_HOLD_SECONDS} seconds may lose it "
    "to another and is then answered after the hand is read again, with the same result. "
    f"A seat is released after {IDLE_SECONDS // 60} minutes without a newly committed input, at the next periodic cleanup. "
    "Resending a completed answer does not refresh this time. If a query says the player has no active game, "
    "start a new game with the same key. Completed queries include successful identical resends."
)


class SeatStorageFull(RuntimeError):
    """The state alone cannot fit, even after evicting every derived cache."""


def _pool_bytes(budget_mb: int, state_nbytes: int, cache_nbytes: int, processes: int) -> int:
    return (budget_mb << 20) - 2 * processes * (state_nbytes + cache_nbytes)


def seat_capacity(*, budget_mb: int, state_nbytes: int, cache_nbytes: int, cache_seats: int, processes: int) -> int:
    """The seats the budget holds beside ``cache_seats`` caches: each seat its state, and for every process a whole
    seat twice over, which covers the starts and the caches two worker generations may be making at one moment."""

    if any(type(value) is not int or value <= 0 for value in (budget_mb, state_nbytes, cache_nbytes, cache_seats, processes)):
        raise ValueError("Seat budget, state and cache bytes, cache count and process count must be positive integers.")
    left = _pool_bytes(budget_mb, state_nbytes, cache_nbytes, processes) - cache_seats * cache_nbytes
    capacity = left // state_nbytes
    if capacity < cache_seats:
        raise ValueError("The seat budget must hold a seat for every cache, and both worker generations.")
    return capacity


def external_capacity(capacity: int, reserve: int) -> int:
    if not 0 < reserve < capacity:
        raise ValueError("Seat capacity must hold both internal and external states.")
    return capacity - reserve


class CachePriority(Enum):
    INTERNAL_FIRST = "internal_first"
    RESERVED_SHARES = "reserved_shares"


@dataclass(frozen = True)
class SeatLimits:
    external: int
    external_rings: int
    internal: int


def seat_limits(*, budget_mb: int, state_nbytes: int, cache_nbytes: int, cache_seats: int,
                processes: int, extra_calls: int, internal_reserve_seats: int, priority: CachePriority) -> SeatLimits:
    """Keep the previous Action state allowance and the rings left by a fully occupied reserve."""
    full = seat_capacity(budget_mb = budget_mb, state_nbytes = state_nbytes, cache_nbytes = cache_nbytes,
                         cache_seats = cache_seats, processes = processes)
    external = external_capacity(full, internal_reserve_seats)
    if priority is CachePriority.INTERNAL_FIRST:
        return SeatLimits(external, 0, internal_reserve_seats)
    rings = max(0, cache_seats - internal_reserve_seats)
    # Concurrent calls beyond the first in each process borrow from the internal
    # state allowance in both generations, leaving the Action allocation intact.
    available = _pool_bytes(budget_mb, state_nbytes, cache_nbytes, processes + extra_calls) - rings * cache_nbytes
    internal = available // state_nbytes - external
    if internal < internal_reserve_seats:
        raise ValueError("Concurrent seat work does not fit beside the internal reserve and Action allocation.")
    return SeatLimits(external, rings, internal)


@dataclass(frozen = True)
class CacheEntry:
    """What a call was let in on, for the check after it."""

    placed: bool  # the seat held no cache and has a place for the one this call makes
    scratch: bool  # a cold internal call borrows space until it returns
    made: int  # the caches its storage had made before the call


class SeatAdmission:
    def __init__(
        self,
        storage: dict,
        *,
        budget_mb: int,
        state_nbytes: int,
        cache_nbytes: int,
        cache_seats: int,
        processes: int,
        extra_calls: int,
        internal_reserve_seats: int,
        priority: CachePriority,
        clock: Callable[[], float] = time.time,
    ) -> None:
        limits = seat_limits(priority = priority, budget_mb = budget_mb, state_nbytes = state_nbytes, cache_nbytes = cache_nbytes,
                             cache_seats = cache_seats, processes = processes, extra_calls = extra_calls,
                             internal_reserve_seats = internal_reserve_seats)
        self.internal_capacity = limits.internal
        self.capacity = limits.external + limits.internal
        self.external_capacity = limits.external
        self.external_rings = limits.external_rings
        self.pool_bytes = _pool_bytes(budget_mb, state_nbytes, cache_nbytes, processes + extra_calls)
        self.state_bytes, self.cache_bytes = state_nbytes, cache_nbytes
        self.caches = cache_seats
        self.storage, self.clock = storage, clock
        # A returning call must publish its ring to the next inventory before
        # that call chooses what to retain. The seat lease covers actual I/O.
        self.accounting = threading.Lock()
        self.scratch: dict[tuple[str, str], int] = {}

    def _inventory(self) -> dict[str, list]:
        return {kind: owner.list() for kind, owner in self.storage.items()}

    def _counts(self, *, cached_only: bool) -> dict[str, int]:
        counts = dict.fromkeys(ORIGINS, 0)
        for kind, seats in self._inventory().items():
            origin = "internal" if kind == "timed" else kind
            counts[origin] += sum(seat.cached for seat in seats) if cached_only else len(seats)
        return counts

    def held(self) -> dict[str, int]:
        return self._counts(cached_only = False)

    def cached(self) -> dict[str, int]:
        return self._counts(cached_only = True)

    def refusal(self, origin: str, seat_id: str) -> SeatCapacityRefusal | None:
        """A new seat's place among the seats, asked at its start: an existing seat starts its next game freely."""

        inventory = self._inventory()
        if seat_id in {seat.seat_id for seat in inventory[origin]}:
            return None
        held = sum(map(len, inventory.values()))
        if origin != "external":
            if (held + 1) * self.state_bytes > self.pool_bytes:
                raise SeatStorageFull(f"State for {held + 1} seats exceeds {self.pool_bytes} bytes without any caches.")
            return None
        if len(inventory["external"]) >= self.external_capacity:
            return SeatCapacityRefusal(refusal = "capacity", capacity = self.external_capacity)
        if held >= self.capacity:
            return SeatCapacityRefusal(refusal = "capacity", capacity = self.capacity)
        return None

    def before_call(self, origin: str, seat_id: str) -> CacheEntry | SeatCapacityRefusal:
        """Use a retained cache, evict for a new one, or lend an internal call its process's scratch space."""
        made = self.storage[origin].caches_made
        if self.storage[origin].cached(seat_id):
            return CacheEntry(placed = False, scratch = False, made = made)
        # A duplicate receipt needs neither a catalog walk nor a ring.
        if origin != "external" and self.storage[origin].contains(seat_id):
            key = origin, seat_id
            with self.accounting:
                self.scratch[key] = self.scratch.get(key, 0) + 1
            return CacheEntry(placed = False, scratch = True, made = made)
        placed = self._make_room(origin, seat_id, scratch = False)
        if not placed and origin == "external":
            return SeatCapacityRefusal(refusal = "capacity", capacity = self.caches)
        return CacheEntry(placed = placed, scratch = False, made = made)

    def after_call(self, origin: str, seat_id: str, entry: CacheEntry) -> None:
        """Recount concurrent allocations, including when eviction raced a call that had a cache at entry."""
        if entry.scratch:
            key = origin, seat_id
            with self.accounting:
                self.scratch[key] -= 1
                if self.scratch[key]:
                    return
                del self.scratch[key]
        if not entry.placed and self.storage[origin].caches_made == entry.made:
            return
        if not self._make_room(origin, seat_id, scratch = entry.scratch):
            self.storage[origin].evict_cache(seat_id)

    def _make_room(self, origin: str, seat_id: str, *, scratch: bool) -> bool:
        """Retain the caller's cache only if it fits beside every state, including a new caller's.

        The least recently used rings outside the Action share give way first. Riichi runtime locks
        each victim and leaves its source state and receipt intact.
        """
        with self.accounting:
            inventory = self._inventory()
            in_flight = set(self.scratch)
        new_seat = all(seat.seat_id != seat_id for seat in inventory[origin])
        held = sum(map(len, inventory.values())) + int(new_seat)
        remaining = self.pool_bytes - held * self.state_bytes
        slots = max(0, min(self.caches, remaining // self.cache_bytes))
        holders = [(kind, seat) for kind, seats in inventory.items() for seat in seats
                   if seat.cached and (kind, seat.seat_id) != (origin, seat_id)
                   and (kind, seat.seat_id) not in in_flight]
        excess = len(holders) + 1 - slots
        if excess <= 0:
            return slots > 0
        # An existing seat has not reduced the budget. Its scratch ring can
        # use one free slot or replace one holder, never drain peer calls.
        if scratch and len(holders) > slots:
            return False
        protected = min(slots, self.external_rings)
        external = sum(kind == "external" for kind, _ in holders)
        raced = False
        for kind, seat in sorted(holders, key = lambda pair: (EVICTION_ORDER[pair[0]], pair[1].last_used)):
            if kind == "external":
                if origin != "external":
                    if external <= protected:
                        continue
                    dropped = self._evict(kind, seat.seat_id, scratch = scratch)
                else:
                    if external < protected or self.clock() - seat.last_used < CACHE_HOLD_SECONDS:
                        continue
                    dropped = self.storage[kind].drop_cache_if_idle(seat.seat_id, CACHE_HOLD_SECONDS)
                external -= int(dropped)
            else:
                # Shrink an overcommitted pool regardless of who discovered it.
                # Only the final eviction competes for the caller's own ring.
                if origin == "external" and external >= protected and (new_seat or excess == 1):
                    break
                if excess == 1 and origin == "internal" and kind == "timed":
                    break
                dropped = self._evict(kind, seat.seat_id, scratch = scratch)
            if dropped:
                excess -= 1
                if excess == 0:
                    return True
            else:
                raced = True
        # A competing worker or the GC may have taken a listed cache. Its disappearance alone does
        # not grant a place to a second worker. Count what remains, including any replacements.
        return not scratch and raced and sum(self.cached().values()) < slots

    def _evict(self, kind: str, seat_id: str, *, scratch: bool) -> bool:
        # Restoring a prefix never requires a busy player to give up a ring.
        if scratch:
            return self.storage[kind].evict_available(seat_id)
        return self.storage[kind].evict_cache(seat_id)
