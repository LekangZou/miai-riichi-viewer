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
"""Serve a built single-page frontend from a FastAPI app."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles


def mount_spa(app: FastAPI, *, frontend_dist: str, routes: list[str]) -> None:
    """Mount ``frontend_dist`` on ``app``: static assets under
    ``/assets`` plus one ``index.html`` handler per entry in ``routes``
    (the game's complete client-routed page list) so direct visits and
    refreshes on those paths work."""
    dist = Path(frontend_dist)
    if not dist.is_dir():
        raise FileNotFoundError(
            f"--frontend-dist points to {dist!r} which is not a directory."
        )
    index_path = dist / "index.html"
    if not index_path.is_file():
        raise FileNotFoundError(
            f"--frontend-dist {dist!r} does not contain index.html."
        )

    async def index() -> FileResponse:
        return FileResponse(str(index_path))

    mount_entry(app, dist, routes, index)


def mount_entry(app: FastAPI, dist: Path, routes: list[str], index: Callable[[], Awaitable[Response]]) -> None:
    """Serve the same entry on each client route, including a viewer's in-memory HTML."""
    app.mount("/assets", StaticFiles(directory = str(dist / "assets")), name = "assets")
    for route in routes:
        app.get(route)(index)


__all__ = ["mount_entry", "mount_spa"]
