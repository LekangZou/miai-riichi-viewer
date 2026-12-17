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
"""The result and refusals of a seat request."""

from dataclasses import dataclass
from typing import Generic, TypeVar

Action = TypeVar("Action")


@dataclass(frozen = True)
class Decision(Generic[Action]):
    request_id: str
    action: Action | None
    timed_out: bool


class SeatConflict(ValueError):
    """A seat identity or request id names different work."""


class SnapshotTooLarge(SeatConflict):
    """The accepted state cannot fit its declared typed snapshot region."""


class UnknownSeat(KeyError):
    """There is no open seat with this identity."""


class CorruptSeat(RuntimeError):
    """Committed storage does not match its declared bytes."""


class StaleRequest(ValueError):
    """A retained request id predates the newest committed answer."""
