// SPDX-License-Identifier: CPAL-1.0
//
// The contents of this file are subject to the Common Public Attribution License Version
// 1.0 (the “License”); you may not use this file except in compliance with the License.
// You may obtain a copy of the License at https://opensource.org/license/CPAL-1.0. The
// License is based on the Mozilla Public License Version 1.1 but Sections 14 and 15 have
// been added to cover use of software over a computer network and provide for limited
// attribution for the Original Developer. In addition, Exhibit A has been modified to be
// consistent with Exhibit B.
// Software distributed under the License is distributed on an “AS IS” basis, WITHOUT
// WARRANTY OF ANY KIND, either express or implied. See the License for the specific
// language governing rights and limitations under the License.
// The Original Code is Miai Riichi Viewer.
// The Initial Developer of the Original Code is nanomena.
// All portions of the code written by nanomena are Copyright (c) 2026 nanomena. All Rights
// Reserved.
import React from 'react';

import { openReconnectingSocket } from './api.js';
import { releaseHeldReload } from './heldReload.js';
import type { FatalSocketErrorCode, ReconnectingSocket } from './api.js';

/** What a page reads of its room's socket: the game's `ServerMessage` without the heartbeat's answers. */
export type RoomMessage<S> = Exclude<S, { type: 'pong' }>;

export type RoomLink = { status: 'connecting' | 'open' } | { status: 'gone'; code: FatalSocketErrorCode };

/** One seat's connection to its room: the same for every game. A page keeps nothing of its own about the socket, so what
 *  happens on a drop, on a room that is gone or on a page older than the server is decided here, once. */
export interface RoomConnection<P> {
  link: RoomLink;
  connected: boolean;
  /** How many times the socket has answered: a new connection's first message is the seat's full state. */
  opens: number;
  move: { submission: string; retry: boolean };
  /** False when the message could not go out; a move goes through `usePendingAction`, which keeps it. */
  send(payload: P): boolean;
  /** Stop for good: the player is leaving. */
  close(): void;
}

export interface RoomConnectionOptions<S extends { type: string }> {
  code: string;
  /** The seat's token; no connection is opened without one. */
  token: string | null;
  /** Every message of the game's `ServerMessage` but the heartbeat's answers. */
  onMessage: (message: RoomMessage<S>) => void;
  /** The room or the seat is gone for good: forget the stored seat. */
  onEnded: () => void;
}

/** `S` is the game's generated `ServerMessage`, `P` its `PageMessage`. */
export function useRoomConnection<S extends { type: string }, P>(options: RoomConnectionOptions<S>): RoomConnection<P> {
  const { code, token } = options;
  const [link, setLink] = React.useState<RoomLink>({ status: 'connecting' });
  const [move, setMove] = React.useState({ submission: '', retry: false });
  const [opens, setOpens] = React.useState(0);
  const socketRef = React.useRef<ReconnectingSocket<P> | null>(null);
  const latest = React.useRef(options);
  latest.current = options;

  React.useEffect(() => {
    if (token === null) return undefined;
    const socket = openReconnectingSocket<S, P>({
      code,
      token,
      onMessage: message => {
        latest.current.onMessage(message as RoomMessage<S>);
        if (message.type === 'state' || message.type === 'room') {
          const snapshot = message as S & { submission: string; refusal: RoomMessage<S> | null };
          setMove({ submission: snapshot.submission, retry: snapshot.refusal !== null });
          if (snapshot.refusal !== null) latest.current.onMessage(snapshot.refusal);
        }
      },
      onStatus: (next, goneCode) => {
        if (next !== 'gone') {
          setLink({ status: next });
          if (next === 'open') setOpens(count => count + 1);
          return;
        }
        if (goneCode === null) throw new Error('The room socket went away without a fatal code.');
        if (goneCode !== 'page_outdated') latest.current.onEnded();
        setLink({ status: 'gone', code: goneCode });
      },
    });
    socketRef.current = socket;
    return () => {
      socketRef.current = null;
      socket.close();
    };
  }, [code, token]);

  return {
    link,
    connected: link.status === 'open',
    opens,
    move,
    send: payload => socketRef.current?.send(payload) ?? false,
    close: () => socketRef.current?.close(),
  };
}

/** A room page draws its table: a page reloaded under a seated player (src/heldReload.ts) paints again in the same frame. */
export function useTableShown(shown: boolean): void {
  React.useLayoutEffect(() => {
    if (shown) releaseHeldReload();
  }, [shown]);
}
