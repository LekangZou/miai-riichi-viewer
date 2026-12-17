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
"""Failures of our own code, kept where they can be seen and replayed.

A fault is anything a valid request runs into because of a defect of ours: the reader refusing a log that came from
Tenhou, Mahjong Soul or our own tables, the tracker losing a game it was given, a background loop raising. It is not a
player's mistake, so the player is not told it was theirs. Each fault is logged at ERROR with its kind, counted by kind
for operator statistics; health counts it once through its app/job record or a background fault event. When given,
its evidence (the input that met it, never an address) is written to ``<directory>/<UTC day>/<kind>-<digest>.json`` so it can be replayed and become a test.

What travels to the request log, and on to the health watcher's alerts, is the fault's kind, its id and its place:
where in our code it happened, a file and a line (``place_of`` an error, ``place_here`` for a fault no error raised).
Its free text and evidence never leave the machine that recorded it.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import sys
import threading
import traceback
from collections import Counter
from pathlib import Path
from typing import Optional

from miai.requests.fields import fault_function
from miai.requests.record import SCHEMA
from miai.requests.sender import RequestLogSender
from miai.server.slots import SlotCounters

log = logging.getLogger("miai.server.faults")
ROOT = Path(__file__).resolve().parents[2]  # the miai.moe checkout


def _place(frames: list[traceback.FrameSummary]) -> str:
    ours = [frame for frame in frames if frame.filename.startswith(f"{ROOT}/")]
    frame = (ours or frames)[-1]
    return f"{frame.filename.removeprefix(f'{ROOT}/')}:{frame.lineno}"


def place_of(error: BaseException) -> str:
    """Where an error was raised: the innermost frame of its traceback in this checkout, else the innermost."""

    frames = traceback.extract_tb(error.__traceback__)
    return _place(frames) if frames else place_here()


def place_here() -> str:
    """The line that records a fault no error raised: the caller's."""

    caller = sys._getframe(1)
    return _place([traceback.FrameSummary(caller.f_code.co_filename, caller.f_lineno, caller.f_code.co_name)])


def _encode(kind: str, evidence: dict) -> tuple[str, str]:
    text = json.dumps(evidence, ensure_ascii = False, sort_keys = True)
    return f"{kind}-{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}", text


class Faults:
    def __init__(self, directory: Optional[str], *, service: str, request_log: RequestLogSender) -> None:
        self.directory = None if directory is None else Path(directory)
        self.service, self.request_log = service, request_log
        self.counts: Counter[str] = Counter()
        self.slots = SlotCounters()
        self.lock = threading.Lock()

    def record(self, kind: str, detail: str, *, place: str, evidence: Optional[dict] = None,
               request_id: str | None = None, job_id: str | None = None) -> str:
        """Count and log a fault, returning the id of its replay evidence and known correlations."""

        now = self.request_log.clock()
        with self.lock:
            self.counts[kind] += 1
            self.slots.note(kind, at = now)
        kept = dict(evidence) if evidence is not None else dict(detail = detail)
        kept.update({key: value for key, value in dict(request_id = request_id, job_id = job_id).items() if value is not None})
        fault_id, text = _encode(kind, kept)
        saved = None
        if self.directory is not None and evidence is not None:
            try:
                saved = self._keep(fault_id, text)
            except OSError as error:
                log.error("A %s fault's evidence could not be written: %s", kind, error)
        log.error("Fault %s: %s (at %s, %s)%s", kind, detail, place, fault_id, "" if saved is None else f" (evidence {saved})")
        if request_id is None and job_id is None:
            self.request_log.send(dict(v = SCHEMA, t = round(now, 3), kind = "fault", service = self.service, fault = fault_id,
                                       fault_kind = kind, place = place, number = self.request_log.fault_number(),
                                       function = fault_function(self.service, kind)))
        return fault_id

    def keep_browser_report(self, evidence: dict) -> None:
        """Retain an unattributed browser event privately, with an occurrence in the service journal."""
        report_id, text = _encode("browser_report", evidence)
        if self.directory is not None:
            self._keep(report_id, text)
        log.info("Unattributed browser report %s", report_id)

    def snapshot(self) -> dict:
        with self.lock:
            return dict(faults = dict(self.counts), fault_slots = self.slots.snapshot())

    def _keep(self, fault_id: str, text: str) -> Path:
        day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        folder = self.directory / day
        folder.mkdir(parents = True, exist_ok = True)
        path = folder / f"{fault_id}.json"
        path.write_text(text, encoding = "utf-8")
        return path


__all__ = ["Faults"]
