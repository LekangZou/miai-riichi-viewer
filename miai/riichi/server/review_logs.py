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
"""Expose the stored game independently of the viewer's page protocol."""

from __future__ import annotations

import asyncio

from fastapi import FastAPI, Request

from miai.riichi.wire import ReviewRecord
from miai.server.errors import PlayerError
from riichi_runtime.game.tenhou6 import recorded_tenhou6_log


def install_review_logs(app: FastAPI) -> None:
    # A public game record, like /log/{id}. An independently installed viewer does
    # not speak the website's PageProtocol or need any of its model output.
    @app.get("/api/review-logs/{id}")
    async def review_log(id: str, request: Request) -> ReviewRecord:
        gateway = request.app.state.gateway

        def record() -> ReviewRecord:
            review = gateway.reviews.payload(id, now = gateway.clock())
            if "edited" in review or not review["results"] or any(result is None for result in review["results"]):
                raise PlayerError("log_not_found", "This review has no complete game record.")
            log = recorded_tenhou6_log(review["events"], results = review["results"])
            return ReviewRecord(log = log, seat = review["seat"], mode = review["mode"])

        return await asyncio.to_thread(record)
