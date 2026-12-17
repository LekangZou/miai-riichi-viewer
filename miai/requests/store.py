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
"""Read the same day streams from the CLI and operator statistics."""

from __future__ import annotations

import datetime as dt
import gzip
import json
import os
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator

from miai.requests.record import REQUEST_ID
from miai.requests.fields import project
from miai.requests.file_cache import FileCache

UTC = dt.timezone.utc


def day_of(t: float) -> str:
    return dt.datetime.fromtimestamp(t, UTC).date().isoformat()


def stream_class(stream: str) -> str:
    return stream.rsplit(".", 1)[-1]


class RequestStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._files: FileCache[list[dict]] = FileCache()

    def paths(self, since: float, until: float) -> Iterator[Path]:
        first, last = day_of(since), day_of(until)
        for folder in sorted(path for path in self.root.iterdir() if path.is_dir()):
            try:
                dt.date.fromisoformat(folder.name)
            except ValueError:
                continue
            if not first <= folder.name <= last:
                continue
            # Enumerating trusted entries, never turning a caller's id/route/address into a pathname.
            streams = {}
            for path in sorted(folder.glob('*.jsonl*')):
                if path.name.endswith(('.jsonl', '.jsonl.gz')):
                    # Archive publication precedes removal of the plain file.
                    streams[path.name.removesuffix('.gz')] = path
            yield from streams.values()

    @staticmethod
    @contextmanager
    def open_stream(path: Path) -> Iterator[BinaryIO]:
        if path.suffix == '.gz':
            with gzip.open(path, 'rb') as source:
                yield source
            return
        try:
            source = path.open('rb')
        except FileNotFoundError:
            # The writer published this same stream's archive after enumeration.
            source = gzip.open(path.with_name(path.name + '.gz'), 'rb')
        with source:
            yield source

    def records(self, since: float, until: float, *, stream: str | None = None) -> Iterator[dict]:
        for path in self.paths(since, until):
            name = path.name.removesuffix(".gz").removesuffix(".jsonl")
            if stream is not None and name != stream:
                continue
            for record in self.read_file(path):
                if since <= record["t"] <= until:
                    yield record

    @staticmethod
    def read_file(path: Path) -> Iterator[dict]:
        with RequestStore.open_stream(path) as lines:
            for line in lines:
                if not line.endswith(b'\n'):
                    break
                yield json.loads(line)

    def projected(self, until: float, *, streams: dict[str, dict[str, float]], fields: tuple[str, ...]) -> list[dict]:
        """Select routes with their own start times. Cache only the selected facts in unchanged closed days."""

        kept, cached = [], set()
        today = day_of(until)
        starts = {name: {route: day_of(t) for route, t in routes.items()} for name, routes in streams.items()}
        for path in self.paths(min(t for routes in streams.values() for t in routes.values()), until):
            name = path.name.removesuffix(".gz").removesuffix(".jsonl")
            routes = frozenset(route for route, day in starts.get(name, {}).items() if day <= path.parent.name)
            if not routes:
                continue

            def load():
                return [project(record, fields) for record in self.read_file(path) if record["route"] in routes]

            if path.parent.name < today:
                with self.open_stream(path) as source:
                    stat = os.fstat(source.fileno())
                    rows = self._files.read_revision(path, load,
                        revision = (stat.st_size, stat.st_mtime_ns, fields, routes))
                cached.add(path)
            else:
                rows = load()
            kept.extend(record for record in rows if streams[name][record["route"]] <= record["t"] <= until)
        self._files.retain(cached)
        return kept

    def tails(self, since: float, until: float, offsets: dict[str, int], *, stream: str | None = None) -> Iterator[tuple[dict, str, int]]:
        """Read only records after each checkpoint's uncompressed byte offset."""

        for path in self.paths(since, until):
            name = path.name.removesuffix(".gz").removesuffix(".jsonl")
            if stream is not None and name != stream:
                continue
            key = f"{path.parent.name}/{name}"
            with self.open_stream(path) as source:
                source.seek(offsets.get(key, 0))
                for line in iter(source.readline, b""):
                    if not line.endswith(b"\n"):
                        break
                    yield json.loads(line), key, source.tell()

    def joined(self, request_id: str, *, until: float) -> dict:
        if REQUEST_ID.fullmatch(request_id) is None:
            raise ValueError("Not a request id.")
        start = float(request_id.split("-", 1)[0])
        records = sorted((record for record in self.records(start - 1, until) if record.get("request_id") == request_id),
                         key = lambda record: record["t"])
        jobs = {record["refs"][field] for record in records if "refs" in record
                for field in ("job", "review") if field in record["refs"] and record["refs"][field] is not None}
        if jobs:
            events = list(self.records(0, until, stream = "job"))
            records.extend(record for record in events if record.get("job_id") in jobs)
            records.sort(key = lambda record: record["t"])
        return dict(request_id = request_id, records = records)

    def bytes(self) -> list[dict]:
        counts: dict[tuple[str, str], int] = defaultdict(int)
        for day in self.root.iterdir():
            if not day.is_dir():
                continue
            try:
                dt.date.fromisoformat(day.name)
            except ValueError:
                continue
            for path in day.iterdir():
                if path.name.endswith((".jsonl", ".jsonl.gz")):
                    stream = path.name.removesuffix(".gz").removesuffix(".jsonl")
                    counts[day.name, stream_class(stream)] += path.stat().st_size
        for path in (self.root / "blobs").glob("*/*.json.gz"):
            stored = path.stat()
            counts[day_of(stored.st_mtime), "blobs"] += stored.st_size
        return [dict(day = day, **{"class": kind}, bytes = size) for (day, kind), size in sorted(counts.items())]
