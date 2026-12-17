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

import { keepHeldMove, takeHeldMove, type HeldMove } from './heldReload.js';

/** A move the page has made ahead of the server, keyed to the server's decision.
 *
 * As AGENTS.md (Live tables) asks of page-local state that runs ahead of the server: the entry is bound to the decision
 * it answers. It goes out at once when the socket is open, and is kept when it is not (a server handing its port to
 * its successor, a dropped connection). Each new connection's first message is the seat's full state: if the same
 * decision stands there, the move was not taken, and it goes out once on that connection; the server refuses any move
 * that answers a decision other than the one it stands at, so a move is never taken twice. Once the server's decision
 * moves on the entry is gone for good, so a key that comes back later finds nothing; the server's refusal of the move
 * made at a decision clears it too, so the controls are usable again.
 *
 * A page reloaded for a new contract (heldReload.ts) keeps its pending move across the reload: the reloaded page sends
 * it once on its first connection if its decision still stands there.
 */
export interface PendingActionState<T, M> {
  /** Keep showing the move through acceptance until the table advances the decision. */
  value: T | null;
  /** True while a move is pending for the current decision. */
  pending: boolean;
  /** The player made move `move` (shown as `value`) at decision `decisionKey`: one per decision. */
  submit(value: T, move: M, decisionKey: string): void;
  /** The server refused the move made at `decisionKey` (its `MoveRefusal` names it): it is pending no more. */
  refuse(decisionKey: string, submission: string): void;
}

interface PendingEntry<T, M> {
  decisionKey: string;
  submission: string;
  heldKey: string;
  value: T;
  move: M;
  /** The connection (`opens`) the move last went out on, or null while it has not gone out. */
  sentOn: number | null;
}

/** `decisionKey` is the server's current decision for this seat (null with no table yet); `opens` counts the socket's
 * openings (`RoomConnection.opens`); `send` puts a move on the open socket, false when it is not open. */
export function usePendingAction<T, M>(decisionKey: string | null, opens: number, { submission, retry }: { submission: string; retry: boolean },
                                        send: (move: M, decisionKey: string, submission: string) => boolean): PendingActionState<T, M> {
  // The initial attempt is named by the decision, including a move held across a contract
  // change. A refusal keeps the decision open and gives each new attempt its own identity.
  const heldKey = retry ? JSON.stringify([decisionKey, submission]) : decisionKey;
  const [entry, setEntry] = React.useState<PendingEntry<T, M> | null>(null);
  // The move a held reload kept, until the first connection's state says whether its decision still stands.
  const carried = React.useRef<HeldMove<T, M> | null | undefined>(undefined);
  if (carried.current === undefined) carried.current = takeHeldMove<T, M>();
  const sending = React.useRef(send);
  sending.current = send;
  const latest = React.useRef({ entry, opens });
  latest.current = { entry, opens };
  // Dropped while rendering (React's pattern for state that follows props): no frame shows a lapsed entry, and it is
  // not there to come back with its key.
  // Acceptance closes the submission before the rules publish the resulting events. Keep
  // the displayed discard for that interval, including across a reconnect, without resending.
  const currentMove = entry !== null && entry.decisionKey === decisionKey
    && (submission === '' || entry.submission === submission);
  if (entry !== null && !currentMove) setEntry(null);
  if (currentMove && !submission && entry.submission) setEntry({ ...entry, submission, heldKey: entry.decisionKey });
  const value = currentMove ? entry.value : null;
  React.useEffect(() => {
    const held = carried.current;
    // Until the page has the server's decision (a table still preparing its drawing passes none), the move waits.
    if (held === null || held === undefined || opens === 0 || decisionKey === null) return;
    carried.current = null;
    if (held.decisionKey === heldKey) {
      setEntry({ decisionKey, heldKey, submission, value: held.value, move: held.move, sentOn: null });
    }
  }, [opens, decisionKey, submission, heldKey]);
  React.useEffect(() => {
    keepHeldMove(entry === null ? null : { decisionKey: entry.heldKey, value: entry.value, move: entry.move });
  }, [entry]);
  // A kept move, or one sent on a connection since lost, goes out once on a connection whose state shows its decision.
  React.useEffect(() => {
    if (!submission || entry === null || entry.decisionKey !== decisionKey || entry.submission !== submission || entry.sentOn === opens) return;
    if (sending.current(entry.move, entry.decisionKey, submission)) setEntry({ ...entry, sentOn: opens });
  }, [entry, decisionKey, opens, submission]);
  const submit = React.useCallback((next: T, move: M, key: string) => {
    const current = latest.current;
    if (current.entry !== null && current.entry.decisionKey === key) return;
    if (!submission || heldKey === null || key !== decisionKey) return;
    const made = { decisionKey: key, submission, heldKey, value: next, move, sentOn: sending.current(move, key, submission) ? current.opens : null };
    latest.current = { ...current, entry: made };
    setEntry(made);
  }, [submission, heldKey, decisionKey]);
  const refuse = React.useCallback(
    (key: string, refused: string) => setEntry(current => (current !== null && current.decisionKey === key && current.submission === refused ? null : current)),
    [],
  );
  return { value, pending: value !== null && submission !== '', submit, refuse };
}
