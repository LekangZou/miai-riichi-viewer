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
"""Attribute page reports using the source maps from the local build.

Render and unavailable reports come from the site's own boundaries. The window also sees errors and rejections
from unrelated scripts. Keep those reports separately unless a frame maps to a bundle the site deployed.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
from collections import OrderedDict
from pathlib import Path

from fastapi import Request

from miai.server.faults import Faults
from miai.server.protocol import PageRouter
from miai.server.wire import PageProblem, PageProblemAnswer

SOURCE_MAPS = Path(__file__).resolve().parents[1]
# What a report keeps of each text: a page's problem is a few lines, and a runaway one stays a report, not a refusal.
MESSAGE_CHARS = 2000
STACK_CHARS = 8000
ROUTE_CHARS = 200
BUILD_CHARS = 200
MAPPED_FRAMES = 12
CACHED_MAPS = 8

_BASE64 = {character: index for index, character in
           enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")}
# A frame's bundle position, as Chrome (``at f (https://x/assets/index-AbC.js:1:2345)``) and Firefox/Safari
# (``f@https://x/assets/index-AbC.js:1:2345``) write it.
_FRAME = re.compile(r"/assets/([A-Za-z0-9_.-]+\.js):(\d+):(\d+)")


def _vlq(text: str) -> list[int]:
    values, value, shift = [], 0, 0
    for character in text:
        digit = _BASE64[character]
        value += (digit & 31) << shift
        if digit & 32:
            shift += 5
            continue
        values.append(-(value >> 1) if value & 1 else value >> 1)
        value, shift = 0, 0
    return values


class SourceMap:
    """One bundle's version-3 source map, decoded once: each generated line's segments, sorted by column."""

    def __init__(self, data: dict) -> None:
        self.sources = [re.sub(r"^(\.\./)+", "", source) for source in data["sources"]]
        self.names = data.get("names", [])
        self.lines: list[list[tuple[int, int, int, int, int | None]]] = []
        source = line = column = name = 0
        for text in data["mappings"].split(";"):
            segments, generated = [], 0
            for piece in text.split(",") if text else ():
                fields = _vlq(piece)
                generated += fields[0]
                if len(fields) < 4:
                    continue
                source, line, column = source + fields[1], line + fields[2], column + fields[3]
                if len(fields) > 4:
                    name += fields[4]
                segments.append((generated, source, line, column, name if len(fields) > 4 else None))
            self.lines.append(segments)

    def find(self, line: int, column: int) -> str | None:
        """``file:line:column`` (and the name, when the map gives one) for a 1-based line and column; None unmapped."""

        if not 0 < line <= len(self.lines):
            return None
        best = None
        for segment in self.lines[line - 1]:
            if segment[0] > column - 1:
                break
            best = segment
        if best is None:
            return None
        _, source, original_line, original_column, name = best
        place = f"{self.sources[source]}:{original_line + 1}:{original_column + 1}"
        return place if name is None else f"{place} ({self.names[name]})"


class SourceMaps:
    """A game's kept source maps, by bundle name, the last few decoded maps held in memory."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.cache: OrderedDict[str, SourceMap | None] = OrderedDict()
        self.lock = threading.Lock()

    def _map(self, bundle: str) -> SourceMap | None:
        with self.lock:
            if bundle in self.cache:
                self.cache.move_to_end(bundle)
                return self.cache[bundle]
        path = self.directory / f"{bundle}.map"
        try:
            decoded = SourceMap(json.loads(path.read_text(encoding = "utf-8")))
        except (OSError, ValueError, KeyError, IndexError):
            decoded = None
        with self.lock:
            self.cache[bundle] = decoded
            while len(self.cache) > CACHED_MAPS:
                self.cache.popitem(last = False)
        return decoded

    def places(self, stack: str) -> list[str]:
        """The stack's first frames that our kept maps resolve, as source file and line. A frame no map of ours resolves
        is left out: what a client wrote never becomes a place."""

        mapped = []
        for match in _FRAME.finditer(stack):
            source_map = self._map(match.group(1))
            place = None if source_map is None else source_map.find(int(match.group(2)), int(match.group(3)))
            if place is not None:
                mapped.append(place)
            if len(mapped) == MAPPED_FRAMES:
                break
        return mapped


def own(places: list[str]) -> list[str]:
    """The places in our own source, not in a dependency's."""

    return [place for place in places if not place.startswith("node_modules/")]


def build_page_problem_router(faults: Faults, maps: SourceMaps) -> PageRouter:
    page = PageRouter()

    @page.post("/api/page-problems")
    async def page_problem(body: PageProblem, request: Request) -> PageProblemAnswer:
        """Keep each report and count the failures attributable to the site."""

        stack, component_stack = body["stack"][:STACK_CHARS], body["component_stack"][:STACK_CHARS]
        frames = await asyncio.to_thread(maps.places, stack)
        components = await asyncio.to_thread(maps.places, component_stack)
        message = body["message"][:MESSAGE_CHARS]
        route = body["route"][:ROUTE_CHARS]
        evidence = dict(kind = body["kind"], route = route, build = body["build"][:BUILD_CHARS], message = message,
                        frames = frames, component_frames = components, stack = stack, component_stack = component_stack,
                        user_agent = request.headers.get("user-agent", "")[:ROUTE_CHARS])
        if body["kind"] in ("error", "rejection") and not frames and not components:
            faults.keep_browser_report(evidence)
        else:
            # A bundled dependency establishes attribution. Prefer our own source for the alert's location.
            where = (own(frames) or own(components) or [f"page {body['kind']}, no frame of ours"])[0]
            faults.record("page_problem", f"{body['kind']} on {route}: {message} at {where}",
                          place = where, evidence = evidence)
        return dict(recorded = True)

    return page


__all__ = ["SOURCE_MAPS", "SourceMap", "SourceMaps", "build_page_problem_router"]
