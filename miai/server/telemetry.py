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
"""System telemetry from local processes, completed table decisions and room observations."""

from __future__ import annotations

import datetime
import math
import os
import sqlite3
import sys
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Protocol

if os.name == "nt":
    import psutil
else:
    import resource

from miai.server.database import Database
from miai.server.room_store import RoomRow, RoomStore

# Recent samples kept for percentiles; totals cover the whole process life.
_DEFAULT_WINDOW = 2048
# Throughput is counted in one-minute buckets over this many trailing minutes,
# apart from the sample window, so it never saturates however busy it gets.
_RATE_MINUTES = 15


class LatencyWindow:
    """Bounded window of recent durations plus lifetime totals.

    ``record`` is called from inference worker threads, so every access
    goes through one lock. Percentiles come from the most recent
    ``capacity`` samples; ``count`` and ``mean_ms`` cover every sample
    since the process started.
    """

    def __init__(self, *, capacity: int = _DEFAULT_WINDOW) -> None:
        if capacity <= 0:
            raise ValueError("LatencyWindow capacity must be positive.")
        self._samples: deque[float] = deque(maxlen = int(capacity))
        # [minute, decisions] for the trailing _RATE_MINUTES minutes.
        self._minutes: deque[list[int]] = deque()
        self._lock = threading.Lock()
        self._count = 0
        self._total_seconds = 0.0

    def record(self, seconds: float) -> None:
        value = float(seconds)
        if not math.isfinite(value) or value < 0.0:
            raise ValueError(f"Latency sample must be a finite non-negative duration, got {seconds!r}.")
        minute = int(time.monotonic() // 60)
        with self._lock:
            self._samples.append(value)
            self._count += 1
            self._total_seconds += value
            if self._minutes and self._minutes[-1][0] == minute:
                self._minutes[-1][1] += 1
            else:
                self._minutes.append([minute, 1])
            while self._minutes[0][0] <= minute - _RATE_MINUTES:
                self._minutes.popleft()

    def snapshot(self) -> dict[str, Any]:
        minute = int(time.monotonic() // 60)
        with self._lock:
            durations = sorted(self._samples)
            count = self._count
            total = self._total_seconds
            recent = sum(n for at, n in self._minutes if at > minute - _RATE_MINUTES)
        return _latency(count, total, durations, recent)


class DecisionTimes:
    """One sample for each completed seat decision. The table worker only reads the latest window."""

    def __init__(self, database: Database) -> None:
        self.database = database
        with database.connection() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS decision_times (
                seq INTEGER PRIMARY KEY, minute INTEGER NOT NULL, seconds REAL NOT NULL, total REAL NOT NULL)""")
            conn.execute("CREATE INDEX IF NOT EXISTS decision_minutes ON decision_times(minute)")

    @staticmethod
    def record_in(conn: sqlite3.Connection, seconds: float) -> None:
        # The decision result and its sample commit together. The append sequence is the lifetime count.
        conn.execute("""INSERT INTO decision_times (minute, seconds, total)
            VALUES (?, ?, ? + COALESCE((SELECT total FROM decision_times ORDER BY seq DESC LIMIT 1), 0))""",
            (int(time.time() // 60), seconds, seconds))

    def snapshot(self) -> dict[str, Any]:
        with self.database.read_transaction() as conn:
            rows = conn.execute("""SELECT seq, seconds, total FROM decision_times
                ORDER BY seq DESC LIMIT ?""", (_DEFAULT_WINDOW,)).fetchall()
            recent = conn.execute("SELECT COUNT(*) FROM decision_times WHERE minute > ?",
                                  (int(time.time() // 60) - _RATE_MINUTES,)).fetchone()[0]
        count, total = (rows[0]["seq"], rows[0]["total"]) if rows else (0, 0.)
        return _latency(count, total, sorted(row["seconds"] for row in rows), recent)


def _latency(count: int, total: float, durations: list[float], recent: int) -> dict[str, Any]:
    return {
        "count": count,
        "window": len(durations),
        "mean_ms": (1000.0 * total / count) if count else None,
        "p50_ms": _percentile_ms(durations, 0.50),
        "p90_ms": _percentile_ms(durations, 0.90),
        "p99_ms": _percentile_ms(durations, 0.99),
        "max_ms": (1000.0 * durations[-1]) if durations else None,
        "per_minute_15m": recent / _RATE_MINUTES,
    }


def _percentile_ms(sorted_seconds: list[float], q: float) -> Optional[float]:
    """Nearest-rank percentile of an ascending list, in milliseconds."""
    if not sorted_seconds:
        return None
    rank = max(1, math.ceil(q * len(sorted_seconds)))
    return 1000.0 * sorted_seconds[rank - 1]


class ProcessClock:
    """Wall-clock start plus a monotonic uptime for one server process."""

    def __init__(self) -> None:
        self._started_monotonic = time.monotonic()
        self.started_at = datetime.datetime.now(datetime.timezone.utc)

    def uptime_seconds(self) -> float:
        return time.monotonic() - self._started_monotonic


def resident_memory_mb() -> Optional[float]:
    """Current resident set size from ``/proc`` (the Linux deploy host).

    Elsewhere there is no portable current-RSS reading without a new
    dependency, so the dashboard shows the peak instead (see
    ``peak_memory_mb``) and this returns None.
    """
    statm = Path("/proc/self/statm")
    if not statm.is_file():
        return None
    resident_pages = int(statm.read_text().split()[1])
    return resident_pages * resource.getpagesize() / (1024.0 * 1024.0)


def peak_memory_mb() -> float:
    if os.name == "nt":
        return psutil.Process().memory_info().peak_wset / 2**20
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # ru_maxrss is bytes on macOS and kilobytes on Linux.
    divisor = 1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0
    return peak / divisor


def store_room_snapshot(
    store: RoomStore,
    *,
    connected_counts: Callable[[], tuple[int, int]],
    pending_bot_tables: Callable[[RoomRow], int],
) -> dict[str, Any]:
    """Live room counts from SQLite ``RoomStore`` plus gateway socket counts."""
    by_mode: dict[str, int] = {}
    pending = 0
    for room in store.list_rooms():
        mode = str(room.meta.get("mode", ""))
        if mode:
            by_mode[mode] = by_mode.get(mode, 0) + 1
        pending += int(pending_bot_tables(room))
    live_sessions, sockets = connected_counts()
    return {
        "rooms_in_memory": sum(by_mode.values()),
        "rooms_by_mode": by_mode,
        "live_sessions": int(live_sessions),
        "connected_sockets": int(sockets),
        "pending_bot_tables": int(pending),
    }


def table_decisions(store: RoomStore) -> dict:
    """The worker's last completed sample. Before its first report the sample window is empty."""
    report = store.observation()
    return LatencyWindow().snapshot() if report is None else report[1]


def match_log_snapshot(path: Optional[Path]) -> dict[str, Any]:
    if path is None:
        return {"configured": False, "size_bytes": None, "modified_at": None}
    log_path = Path(path)
    if not log_path.exists():
        return {"configured": True, "size_bytes": 0, "modified_at": None}
    stat = log_path.stat()
    return {
        "configured": True,
        "size_bytes": int(stat.st_size),
        "modified_at": datetime.datetime.fromtimestamp(
            stat.st_mtime, tz = datetime.timezone.utc,
        ).isoformat(),
    }


class QueryStatsSource(Protocol):
    async def stats(self) -> dict: ...


@dataclass(frozen = True)
class ResidentHands:
    """Per-hand bot state a stateful backend holds in memory.

    ``resident`` hands are held now, of the ``capacity`` that fit. A hand
    dropped while still in play is replayed from its first move on its next
    bot decision; ``rebuilt`` counts those replays since the process started.
    A count that keeps rising means the capacity is too small for the tables
    in play.
    """

    resident: int
    capacity: int
    rebuilt: int


ResidentHandsSource = Callable[[], ResidentHands | None]


class SystemTelemetry:
    """The live technical panel of one server process.

    Pulls together what the process already tracks — rooms in memory, the
    bot's gameplay decision latencies, the action API's query accounting and
    the match log file — at the moment the dashboard asks. The game supplies
    how many of a room's bot baseline tables are still playing out, and what
    per-hand state its bot backend holds (``None`` for a backend that keeps
    none).
    """

    def __init__(
        self,
        *,
        rooms_snapshot: Callable[[], dict[str, Any]],
        decision_latency_snapshot: Callable[[], dict[str, Any]],
        action_queries: QueryStatsSource,
        match_log_path: Optional[Path],
        resident_hands: ResidentHandsSource | None,
    ) -> None:
        self._clock = ProcessClock()
        self._rooms_snapshot = rooms_snapshot
        self._decision_latency_snapshot = decision_latency_snapshot
        self._action_queries = action_queries
        self._match_log_path = match_log_path
        self._resident_hands = resident_hands

    async def snapshot(self) -> dict[str, Any]:
        rooms_payload = self._rooms_snapshot()
        decisions_payload = self._decision_latency_snapshot()
        hands = None if self._resident_hands is None else self._resident_hands()
        return {
            "server": {
                "started_at": self._clock.started_at.isoformat(),
                "uptime_seconds": self._clock.uptime_seconds(),
                "memory_rss_mb": resident_memory_mb(),
                "memory_peak_mb": peak_memory_mb(),
            },
            "rooms": rooms_payload,
            "bot_decisions": decisions_payload,
            "bot_hands": None if hands is None else asdict(hands),
            "action_api": await self._action_queries.stats(),
            "match_log": match_log_snapshot(self._match_log_path),
        }


__all__ = [
    "LatencyWindow",
    "ProcessClock",
    "QueryStatsSource",
    "ResidentHands",
    "SystemTelemetry",
    "match_log_snapshot",
    "peak_memory_mb",
    "resident_memory_mb",
    "store_room_snapshot",
]
