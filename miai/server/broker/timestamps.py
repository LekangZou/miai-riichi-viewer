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
"""The shared signed-integer microsecond domain for envelopes and admissions."""

MICROSECONDS = 1_000_000
MAX_MICROSECONDS = (1 << 63) - 1


def timestamp_microseconds(seconds: float) -> int:
    if seconds > MAX_MICROSECONDS / MICROSECONDS:
        raise ValueError('A broker timestamp exceeds signed 64-bit microseconds.')
    value = round(seconds * MICROSECONDS)
    if not 0 <= value <= MAX_MICROSECONDS:
        raise ValueError('A broker timestamp exceeds signed 64-bit microseconds.')
    return value


def enqueue_seconds(headers: dict) -> float:
    value = headers['enqueued_at_us']
    if type(value) is not int or not 0 <= value <= MAX_MICROSECONDS:
        raise ValueError('The enqueue header must be a nonnegative signed 64-bit integer in microseconds.')
    return value / MICROSECONDS
