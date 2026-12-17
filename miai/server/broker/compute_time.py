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
"""A delivery's compute clock follows its handler into asyncio.to_thread."""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from typing import Callable, Iterator


class ComputeTime:
    def __init__(self, clock: Callable[[], float], began: float) -> None:
        self.clock, self.began = clock, began
        self.lock = Lock()
        self.waiting: float | None = None
        self.external = False

    def elapsed(self) -> float:
        with self.lock:
            return (self.clock() if self.waiting is None else self.waiting) - self.began

    @contextmanager
    def wait(self) -> Iterator[None]:
        with self.lock:
            self.external = True
            self.waiting = self.clock()
        try:
            yield
        finally:
            with self.lock:
                self.began += self.clock() - self.waiting
                self.waiting = None


current: ContextVar[ComputeTime | None] = ContextVar('delivery_compute_time', default = None)


@contextmanager
def external_wait() -> Iterator[None]:
    timer = current.get()
    if timer is None:
        # A standalone connection probe has no worker deadline.
        yield
    else:
        with timer.wait():
            yield
