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
"""Canonical data records; constructors are never selected by stored input."""

import hashlib
import json
import struct

from .decision import CorruptSeat


def encoded(value) -> bytes:
    return json.dumps(value, allow_nan = False, sort_keys = True, separators = (",", ":")).encode()


def unique_fields(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise CorruptSeat("Repeated record field.")
        value[key] = item
    return value


def invalid_constant(value):
    raise CorruptSeat("Nonfinite record number.")


def decoded(data: bytes):
    try:
        return json.loads(data, object_pairs_hook = unique_fields, parse_constant = invalid_constant)
    except (ValueError, TypeError, UnicodeError) as error:
        raise CorruptSeat("Invalid record encoding.") from error


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def envelope(value) -> bytes:
    return encoded(dict(value = value, sha256 = digest(encoded(value)))) + b"\n"


def read_envelope(data: bytes):
    record = decoded(data)
    if type(record) is not dict or set(record) != {"value", "sha256"} or record["sha256"] != digest(encoded(record["value"])):
        raise CorruptSeat("Record checksum mismatch.")
    return record["value"]


def is_hex_id(value) -> bool:
    return type(value) is str and len(value) == 32 and all(c in "0123456789abcdef" for c in value)


UINT64_MAX = (1 << 64) - 1
RECENT_REQUESTS = 8
REGION_LENGTH = struct.Struct("<Q")


def receipt(value):
    if type(value) is not dict or set(value) != {"request_id", "digest", "action", "timed_out"}:
        raise CorruptSeat("Invalid decision receipt fields.")
    if not is_hex_id(value["request_id"]) or type(value["timed_out"]) is not bool:
        raise CorruptSeat("Invalid decision receipt request id or status.")
    if type(value["digest"]) is not str or len(value["digest"]) != 64 or any(c not in "0123456789abcdef" for c in value["digest"]):
        raise CorruptSeat("Invalid decision receipt digest.")
    if value["timed_out"] and value["action"] is not None:
        raise CorruptSeat("A timed-out receipt cannot contain an action.")
    return value
