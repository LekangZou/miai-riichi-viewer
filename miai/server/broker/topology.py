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
"""Validated broker configuration; mutable queue limits live in policies."""

from __future__ import annotations

from dataclasses import MISSING, dataclass, fields
from pathlib import Path
import re
import stat
import tomllib
from typing import TypeVar, get_args
from urllib.parse import unquote, urlsplit

from miai.server.errors import PlayerErrorCode
from miai.requests.fields import FAULT_FUNCTIONS

TOPOLOGY_PATH = Path(__file__).resolve().parents[2] / "broker.toml"
WORK, EVENTS = "work", "events"
NAME = re.compile(r"[a-z][a-z0-9._-]*")
T = TypeVar("T")


def arguments(cls: type, value: object) -> dict:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise ValueError(f"{cls.__name__} must be a table with string keys.")
    declared = {field.name: field for field in fields(cls)}
    unknown = value.keys() - declared.keys()
    missing = {name for name, field in declared.items() if field.default is MISSING and field.default_factory is MISSING} - value.keys()
    if unknown or missing:
        raise ValueError(f"{cls.__name__}: unknown keys {sorted(unknown)}, missing keys {sorted(missing)}.")
    return value


def integer(name: str, value: object, *, minimum: int = 1, maximum: int | None = None) -> None:
    if type(value) is not int or value < minimum or maximum is not None and value > maximum:
        raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}].")


def named(cls: type[T], values: object) -> dict[str, T]:
    if type(values) is not dict or any(type(name) is not str or NAME.fullmatch(name) is None for name in values):
        raise ValueError("Broker configuration names contain only lowercase letters, digits, dots, underscores and hyphens.")
    return {name: cls(**arguments(cls, value)) for name, value in values.items()}


@dataclass(frozen = True)
class BrokerSettings:
    user: str
    vhost: str
    management_port: int
    prometheus_port: int
    epmd_port: int
    connection_wait_seconds: int

    def __post_init__(self) -> None:
        if type(self.user) is not str or self.user != "miai" or type(self.vhost) is not str or self.vhost != "miai":
            raise ValueError("The broker user and vhost are miai.")
        for name in ("management_port", "prometheus_port", "epmd_port"):
            integer(name, getattr(self, name), maximum = 65535)
        integer("connection_wait_seconds", self.connection_wait_seconds)


@dataclass(frozen = True)
class QueueSettings:
    exchange: str
    delivery_limit: int
    consumer_timeout: int
    application_limit: int
    wire_limit: int
    watchdog_floor: int
    max_length: int
    game: str | None = None
    fault_code: str | None = None
    admission_limit: int | None = None

    def __post_init__(self) -> None:
        if type(self.exchange) is not str or self.exchange != WORK:
            raise ValueError("A queue uses the work exchange.")
        if self.game is not None and (type(self.game) is not str or re.fullmatch(r"[a-z][a-z0-9]*", self.game) is None):
            raise ValueError("A queue's game contains lowercase letters and digits.")
        if self.fault_code is not None and (type(self.fault_code) is not str
                or self.fault_code not in {*get_args(PlayerErrorCode), *FAULT_FUNCTIONS}):
            raise ValueError("A queue fault code must be a declared player error code.")
        if self.admission_limit is not None:
            integer("admission_limit", self.admission_limit)
        integer('max_length', self.max_length)
        for name in ("delivery_limit", "consumer_timeout", "application_limit", "wire_limit", "watchdog_floor"):
            integer(name, getattr(self, name))

        if not self.application_limit < self.wire_limit < self.delivery_limit:
            raise ValueError('Application, wire and broker limits must be strictly increasing.')


@dataclass(frozen = True)
class PoolSettings:
    queues: list[str]
    processes: int
    prefetch: int
    slots: int
    threads: int
    cpus: list[int]
    cpu_weight: int
    shared_slots: bool = False

    def __post_init__(self) -> None:
        if type(self.queues) is not list or not self.queues or any(type(queue) is not str for queue in self.queues):
            raise ValueError("A pool consumes a nonempty list of queue names.")
        for name in ("processes", "prefetch", "slots", "threads"):
            integer(name, getattr(self, name))
        integer("cpu_weight", self.cpu_weight, maximum = 10000)
        if type(self.shared_slots) is not bool:
            raise ValueError("shared_slots must be a boolean.")
        if self.prefetch < self.slots:
            raise ValueError("Prefetch must cover the consumer's compute slots.")
        if len(set(self.queues)) != len(self.queues):
            raise ValueError("A pool consumes a queue once.")
        if type(self.cpus) is not list or any(type(cpu) is not int or cpu < 0 for cpu in self.cpus):
            raise ValueError("A CPU set is an explicit list of nonnegative CPU numbers; an empty list is unrestricted.")
        if len(set(self.cpus)) != len(self.cpus):
            raise ValueError("A CPU set cannot repeat a CPU.")


@dataclass(frozen = True)
class Topology:
    broker: BrokerSettings
    queues: dict[str, QueueSettings]
    pools: dict[str, PoolSettings]

    def __post_init__(self) -> None:
        if type(self.broker) is not BrokerSettings:
            raise ValueError("Topology needs validated broker settings.")
        for name, cls in (("queues", QueueSettings), ("pools", PoolSettings)):
            values = getattr(self, name)
            if type(values) is not dict or any(type(value) is not cls for value in values.values()):
                raise ValueError(f"Topology {name} must contain validated settings.")
        names = [self.broker.user, self.broker.vhost, *self.queues, *self.pools]
        if any(type(name) is not str or NAME.fullmatch(name) is None for name in names):
            raise ValueError("Broker configuration names contain only lowercase letters, digits, dots and hyphens.")
        for name, queue in self.queues.items():
            if queue.exchange == WORK and (queue.game is None or queue.fault_code is None):
                raise ValueError("A work queue must name its game and fault code for durable status and fault attribution.")
            if queue.game is not None and not name.startswith(queue.game + "."):
                raise ValueError("A game queue must belong to its configured game's namespace.")
        consumed = [queue for pool in self.pools.values() for queue in pool.queues]
        if sorted(consumed) != sorted(self.queues):
            raise ValueError("Every declared queue belongs to exactly one pool.")

    @classmethod
    def parse(cls, value: object) -> Topology:
        data = arguments(cls, value)
        return cls(BrokerSettings(**arguments(BrokerSettings, data["broker"])),
                   named(QueueSettings, data["queues"]), named(PoolSettings, data["pools"]))

    @classmethod
    def load(cls, path: Path = TOPOLOGY_PATH) -> Topology:
        with path.open("rb") as source:
            return cls.parse(tomllib.load(source))

    def drain_seconds(self, pool: PoolSettings) -> int:
        """Longest a pool's held deliveries take to finish once its consumers stop.

        A queue's consumer_timeout backstops one delivery's computation. Separate
        slots finish their queues' deliveries side by side; shared slots hold up to
        `prefetch` deliveries of every queue and finish them one after another."""
        backstops = [self.queues[queue].consumer_timeout for queue in pool.queues]
        return pool.prefetch * sum(backstops) if pool.shared_slots else max(backstops)

    def policy(self, name: str) -> dict:
        """A queue's broker policy. A delivery waiting behind a shared slot keeps its
        acknowledgement until every delivery its pool may hold has finished."""
        queue = self.queues[name]
        pool = next(pool for pool in self.pools.values() if name in pool.queues)
        timeout = self.drain_seconds(pool) if pool.shared_slots else queue.consumer_timeout
        return {"delivery-limit": queue.delivery_limit, "consumer-timeout": timeout * 1000,
                "overflow": "reject-publish", "max-length": queue.max_length}


@dataclass(frozen = True, repr = False)
class Credentials:
    url: str
    user: str
    password: str
    port: int
    vhost: str


def read_credentials(path: Path, settings: BrokerSettings) -> Credentials:
    """Read an owner-only AMQP locator, never embedding credentials in errors."""

    mode = path.stat().st_mode
    if not stat.S_ISREG(mode) or stat.S_IMODE(mode) & 0o077:
        raise ValueError("The broker URL must be in an owner-only regular file.")
    url = path.read_text(encoding = "utf-8").strip()
    try:
        parsed = urlsplit(url)
        user, password = unquote(parsed.username or ""), unquote(parsed.password or "")
        vhost, port = unquote(parsed.path.removeprefix("/")), parsed.port
        valid = (parsed.scheme == "amqp" and parsed.hostname == "127.0.0.1" and port is not None and port > 0
                 and user == settings.user and vhost == settings.vhost and password
                 and "\n" not in password and "\r" not in password and not parsed.fragment and not parsed.query)
    except ValueError:
        raise ValueError("The broker URL is invalid.") from None
    if not valid:
        raise ValueError("The broker URL must name the configured user/vhost and an explicit loopback AMQP port.")
    return Credentials(url, user, password, port, vhost)
