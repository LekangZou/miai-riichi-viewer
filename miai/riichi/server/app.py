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
"""Riichi stateless table gateway, editor and action backend; reviews and links use the gateway."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from functools import partial
import logging
import time
from typing import AsyncIterator, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from riichi_runtime.game.tenhou6 import tenhou6_log

from miai.requests.middleware import facts
from miai.requests.sender import RequestLogSender
from miai.requests.store import RequestStore
from miai.requests.visitors import client_of, visitor_address
from miai.riichi.action_inputs import MJAI_HISTORY
from miai.riichi.backend import Backend
from miai.riichi.branch_deals import draw_deal, system_shuffle
from miai.riichi.human import HumanCheck

from miai.riichi.analysis_routes import GatewayState, install_analysis
from miai.riichi.review_requests import LogOrigins
from miai.riichi.messages import ReviewRun
from miai.riichi.game_book import ROOM_PLAYERS
from miai.riichi.review_requests import LinkCounters, RequestAdmission, TABLE, check_point, refused
from miai.riichi.server.action_docs import ACTION_API_DESCRIPTION, EXAMPLE_INPUTS
from miai.riichi.server.action_options import OPTIONS_SECONDS, AddressPace, add_options_route
from miai.riichi.table_commands import TableGateway
from miai.riichi.wire import (
    BranchRequest,
    HumanCheck as HumanCheckResponse,
    KeptLog,
    LeftTable,
    OpenedTable,
    PageMessage,
    ReviewProgress,
    ReviewRecord,
    RoomInfo,
    SeatRequest,
    ServerMessage,
    TableRequest,
)
from miai.server.action_follow import FollowStats
from miai.server.broker.client import BrokerUnavailable
from miai.server.broker.limits import QueueFull
from miai.server.broker.messages import MessagePriority
from miai.server.broker.commands import Commands, Receipt, install_commands
from miai.server.errors import (
    PlayerError,
    install_error_handlers,
    page_fault_recorder,
    refusal_http_error,
    service_unavailable_response,
)
from miai.server.inference import ActionQueryService, BATCH_SECONDS, build_action_router
from miai.server.lifecycle import GameServer
from miai.server.page_problems import SOURCE_MAPS, SourceMaps, build_page_problem_router
from miai.server.protocol import PageProtocol, PageRouter, identity_for
from miai.server.room_bus import BrokerRoomBus, RoomBus
from miai.server.room_gateway import build_room_gateway
from miai.server.spa import mount_spa

log = logging.getLogger("miai.riichi.server")

class TableGatewayAdapter:
    """The shared stateless room gateway's hooks for Riichi live tables."""

    inbound = PageMessage
    outbound = ServerMessage
    room_answer = RoomInfo

    def __init__(self, tables: TableGateway) -> None:
        self.tables = tables
        self.bot_identity = tables.bots_by_players[4]

    async def submit_action(
        self,
        code: str,
        seat: str,
        action: dict,
        decision_key: str,
        *,
        token: str,
        submission: str,
        request_id: str,
    ) -> None:
        await self.tables.action(
            code = code,
            seat = seat,
            action = action,
            decision_key = decision_key,
            token = token,
            submission = submission,
            request_id = request_id,
        )

    async def submit_extra(self, code: str, seat: str, message: dict, *, token: str, request_id: str) -> None:
        raise TypeError(f"Riichi pages send no {message['type']!r} message.")


PLAYER_PATHS = [
    "/",
    "/play",
    "/e",
    "/p/{code}",
    "/r/{id}",
    "/r/{id}/simulate/{at}/{belief}",
    "/r/{id}/take-over/{at}/{belief}",
]

PAGE_PATHS = [
    *PLAYER_PATHS,
    "/vs/{name}",
    "/debug",
    "/changelog",
    "/understand",
    "/stats",
    "/health",
]


def check_table_capacity(body: TableRequest, tables: TableGateway) -> None:
    try:
        tables.check_capacity()
        tables.seats.check("table", ROOM_PLAYERS[body.mode] - 1, tables = tables.promised_seats())
    except PlayerError as error:
        raise refused(error) from None


async def submit_table(body: TableRequest, request: Request, tables: TableGateway, *, request_id: str) -> OpenedTable:
    """Publish through the same command and receipt path for both clients."""
    try:
        if body.single and body.east:
            raise ValueError("A single hand is East 1 of a hanchan, not of an East-only game.")
        length = "single" if body.single else "east" if body.east else "south"
        opened = await tables.open(
            mode = body.mode,
            address = visitor_address(request.headers.get("x-visitor")),
            length = length,
            style = body.style,
            display_name = body.display_name,
            client = client_of(request.headers.get("user-agent")),
            request_id = request_id,
        )
    except QueueFull:
        return service_unavailable_response("Tables are busy. Try again.")
    except PlayerError as error:
        raise refused(error) from None
    except ValueError as error:
        raise refusal_http_error(error) from None
    return opened


def create_app(
    *,
    request_log: RequestLogSender,
    request_store: RequestStore,
    backend: Backend,
    frontend_dist: Optional[str],
    human: Optional[HumanCheck] = None,
    tables: Optional[TableGateway] = None,
    room_bus: Optional[RoomBus] = None,
    action_batch_seconds: float = BATCH_SECONDS,
) -> GameServer:
    """Riichi room gateway with local Action inference and broker-backed table play."""

    faults = backend.faults
    if tables is not None:
        adapter = TableGatewayAdapter(tables)
        kit = build_room_gateway(
            service = "riichi",
            request_log = request_log,
            title = "Miai Riichi Viewer",
            store = tables.store,
            adapter = adapter,
            faults = faults,
            bus = room_bus,
            state = tables,
            state_attr = "tables",
        )
        app = kit.app
    else:
        kit = None
        app = FastAPI(title = "Miai Riichi Viewer")
        install_commands(app, Commands(backend.jobs.database))
        install_error_handlers(app, record_fault = page_fault_recorder(faults))
        app.add_middleware(PageProtocol, protocol = identity_for("riichi"))
        app.state.request_service = "riichi"
        app.state.request_log = request_log
        app.add_middleware(CORSMiddleware, allow_origins = ["*"], allow_methods = ["*"], allow_headers = ["*"])

    app.state.faults = faults
    app.state.backend = backend
    action_follow = FollowStats(request_store, "riichi", MJAI_HISTORY)
    action_queries = ActionQueryService(
        backend.seats,
        follow_stats = action_follow,
        max_pending = backend.seats.batch_limit,
        batch_seconds = action_batch_seconds,
    )
    app.state.action_queries = action_queries
    action_router = build_action_router(
        action_queries,
        request_log = request_log,
        follow_stats = action_follow,
        description = ACTION_API_DESCRIPTION,
        example_inputs = EXAMPLE_INPUTS,
    )
    allowances = backend.allowances
    pace = (AddressPace(OPTIONS_SECONDS, database = backend.jobs.database, clock = time.time)
            if allowances is not None else None)
    add_options_route(
        action_router,
        action_queries,
        backend.seats,
        pace = pace,
        example_inputs = EXAMPLE_INPUTS,
    )
    app.include_router(action_router)
    links = LinkCounters()
    app.state.allowances = allowances
    admission = RequestAdmission(human, links)
    install_analysis(app)

    page = PageRouter()

    # A public game record, like /log/{id}. An independently installed viewer does
    # not speak the website's PageProtocol or need any of its model output.
    @app.get("/api/review-logs/{id}")
    async def review_log(id: str, request: Request) -> ReviewRecord:
        gateway = request.app.state.gateway

        def record() -> ReviewRecord:
            review = gateway.reviews.payload(id, now = gateway.clock())
            if "edited" in review or not review["results"] or any(result is None for result in review["results"]):
                raise PlayerError("log_not_found", "This review has no complete game record.")
            log = tenhou6_log(review["events"], names = review["names"], east = review["east"])
            for hand, result in zip(log["log"], review["results"], strict = True):
                hand[-1] = result
            return ReviewRecord(log = log, seat = review["seat"], mode = review["mode"])

        return await asyncio.to_thread(record)

    @page.get("/api/human-check")
    async def human_check() -> HumanCheckResponse:
        """Tell the page which services it can use before it sends requests."""

        return dict(site_key = human.site_key if human is not None else None,
                    majsoul_links = backend.majsoul_links, tenhou_dispatch = False,
                    health = False)

    @app.exception_handler(BrokerUnavailable)
    async def unavailable(request, error):
        return service_unavailable_response("Analysis is unavailable. Try again.")

    if tables is not None:


        @page.post("/api/rooms", responses = {202: {"model": Receipt}})
        async def open_table(body: TableRequest, request: Request) -> OpenedTable:
            """A new table against Miai: the player's seat and the token that holds it."""

            check_table_capacity(body, tables)
            await admission.checked(request.headers.get("x-human-check"), request)
            return await submit_table(body, request, tables,
                                      request_id = facts(request).get("request_id") or request_log.request_id())

        @page.post("/api/rooms/{code}/leave", responses = {202: {"model": Receipt}})
        async def leave_table(code: str, body: SeatRequest, request: Request) -> LeftTable:
            try:
                return await tables.leave(code = code, player_token = body.player_token,
                                          request_id = facts(request).get("request_id") or request_log.request_id())
            except PlayerError as error:
                raise refused(error) from None
            except QueueFull:
                return service_unavailable_response("Tables are busy. Try again.")

        @page.post("/api/rooms/{code}/log")
        async def table_log(code: str, body: SeatRequest) -> KeptLog:
            """Where a finished table's game is kept, for its player only."""

            try:
                return await tables.log(code = code, player_token = body.player_token)
            except PlayerError as error:
                raise refused(error) from None

        @page.post("/api/rooms/{code}/review")
        async def review_table(code: str, body: SeatRequest, request: Request) -> ReviewProgress:
            try:
                room = await asyncio.to_thread(tables.store.get, code)
                if room is None:
                    raise PlayerError("room_not_found", f"Table {code!r} not found.")
                if room.tokens.get(body.player_token) is None:
                    raise PlayerError("invalid_token", "That token holds no seat at this table.")
                producer = app.state.reviews
                existing_review = room.header.get("review_id")
                if existing_review is not None:
                    return producer.progress(existing_review, now = time.time())
                info = await tables.review_input(
                    code = code,
                    player_token = body.player_token,
                )
                descriptor = await asyncio.to_thread(producer.descriptor, "review", "riichi.prepared.v4")
                asked = ReviewRun(
                    log = info["log"],
                    seat = info["seat"],
                    mode = info["mode"],
                    source = TABLE,
                    client = client_of(request.headers.get("user-agent")),
                    miai_seats = info["miai_seats"],
                )
                noted = backend.request_facts(request)
                answer = await producer.review(
                    asked,
                    "riichi.prepared.v4",
                    await asyncio.to_thread(producer.table_model, asked, descriptor, room.header),
                    priority = MessagePriority.HIGH,
                    request_id = noted["request_id"],
                    now = time.time(),
                    pace = descriptor["queues"]["riichi.prepared.v4"]["pace"],
                )
                noted.setdefault("refs", {}).update(review = answer["id"], job = answer["id"])
            except QueueFull as error:
                raise refused(PlayerError("review_queue_full", f"{error.limit} reviews are waiting.")) from None
            except PlayerError as error:
                raise refused(error) from None
            await asyncio.to_thread(tables.store.update_header, code, {"review_id": answer["id"]})
            return answer

        @page.post("/api/reviews/{id}/take-over", responses = {202: {"model": Receipt}})
        async def take_over_review(id: str, body: BranchRequest, request: Request) -> OpenedTable:
            """A single-hand table from point ``at`` of the review's game."""

            try:
                tables.check_capacity()
            except PlayerError as error:
                raise refused(error) from None
            await admission.checked(request.headers.get("x-human-check"), request)
            try:
                facts(request).setdefault("refs", {})["review"] = id
                payload = await asyncio.to_thread(stored_review, id)
                tables.seats.check("table", len(payload["names"]) - 1, tables = tables.promised_seats())
                check_point(payload["events"], body.at)
                opened = await tables.from_review(
                    address = visitor_address(request.headers.get("x-visitor")),
                    events = payload["events"],
                    at = body.at,
                    belief = body.belief,
                    seat = payload["seat"],
                    style = payload["mode"],
                    names = payload["names"],
                    source_length = "east" if payload["east"] else "south",
                    review = id,
                    client = client_of(request.headers.get("user-agent")),
                    request_id = facts(request).get("request_id") or request_log.request_id(),
                )
            except QueueFull:
                return service_unavailable_response("Tables are busy. Try again.")
            except PlayerError as error:
                raise refused(error) from None
            return opened

    def stored_review(id: str) -> dict:
        return app.state.reviews.branch_source(id, now = time.time())

    app.include_router(page)
    app.include_router(build_page_problem_router(faults, SourceMaps(SOURCE_MAPS / "riichi/frontend/dist/maps")))

    if frontend_dist:
        mount_spa(
            app,
            frontend_dist = str(frontend_dist),
            routes = PAGE_PATHS,
        )

    @dataclass
    class RiichiServer:
        app: FastAPI

        @asynccontextmanager
        async def started(self) -> AsyncIterator[None]:
            async with AsyncExitStack() as connections:
                app.state.reviews = await connections.enter_async_context(backend.connected())
                app.state.gateway = GatewayState(app.state.reviews, Commands(backend.jobs.database),
                    app.state.reviews.publisher, admission, allowances, LogOrigins(backend.jobs.database),
                    backend.logs, faults, backend.request_facts, partial(draw_deal, shuffle = system_shuffle))
                if tables is not None and tables.commands.client is None:
                    tables.commands.connect(app.state.reviews.publisher)
                    connections.callback(tables.commands.disconnect, app.state.reviews.publisher)
                if kit is not None:
                    def bus() -> RoomBus:
                        return room_bus if room_bus is not None else BrokerRoomBus(app.state.reviews.publisher)

                    await connections.enter_async_context(kit.started(bus_factory = bus))
                yield

    return RiichiServer(app)
