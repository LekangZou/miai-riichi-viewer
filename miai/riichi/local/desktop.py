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
"""Run the private viewer with a lifetime owned by its Electron parent."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import os
import socket
import threading

import uvicorn

from miai.riichi.local.__main__ import open_viewer
from miai.server.lifecycle import GameServer
from miai.server.main import install_lifespan, served
from miai.server.revision import running_commit


class DesktopServer(uvicorn.Server):
    """Only the process that warmed its workers and bound the socket can announce the port."""

    def __init__(self, config: uvicorn.Config, owner: tuple[int, int]) -> None:
        super().__init__(config)
        self.owner = owner

    def run(self, sockets: list[socket.socket] | None = None) -> None:
        # Chromium can reset a socket while navigating. On Windows the proactor can
        # then fail before detaching that transport, leaving Server.wait_closed()
        # pending after the last window closes. The desktop only serves local sockets.
        asyncio.run(self.serve(sockets = sockets), loop_factory = asyncio.SelectorEventLoop)

    async def main_loop(self) -> None:
        # Uvicorn enters its main loop after lifespan startup and successful listen.
        # Closing the private channel also handles an Electron crash during warm-up.
        loop = asyncio.get_running_loop()

        reader, writer = self.owner

        def disconnected() -> None:
            self.should_exit = True

        def monitor() -> None:
            try:
                os.read(reader, 1)
            finally:
                loop.call_soon_threadsafe(disconnected)

        listener, = self.servers
        address, = listener.sockets
        port = address.getsockname()[1]
        try:
            os.write(writer, port.to_bytes(2, 'big'))
        except (BrokenPipeError, ConnectionResetError):
            return
        threading.Thread(target = monitor, daemon = True).start()
        await super().main_loop()


def parent_pipes() -> tuple[int, int]:
    """Reserve binary stdout for readiness. Uvicorn and libraries log to stderr."""
    writer = os.dup(1)
    os.dup2(2, 1)
    if os.name == "nt":
        import msvcrt
        msvcrt.setmode(writer, os.O_BINARY)
    return 0, writer


def desktop_server(game: GameServer, owner: tuple[int, int], port: int) -> DesktopServer:
    game.app.state.served_commit = running_commit()
    install_lifespan(game)
    config = uvicorn.Config(served(game.app), host = '127.0.0.1', port = port, lifespan = 'on')
    return DesktopServer(config, owner)


def main() -> None:
    parser = argparse.ArgumentParser(description = __doc__)
    parser.add_argument('--data', type = Path, required = True)
    parser.add_argument('--port', type = int, required = True)
    parser.add_argument('--models', type = Path, required = True)
    args = parser.parse_args()
    owner = parent_pipes()
    with open_viewer(args.data, args.models) as game:
        desktop_server(game, owner, args.port).run()


if __name__ == '__main__':
    main()
