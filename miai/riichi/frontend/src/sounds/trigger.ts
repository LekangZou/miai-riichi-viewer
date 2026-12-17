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
import type { TableState } from '../board/replay.js';

/** The moves that sound at a desktop table, in the order the settings list them. */
export const SOUND_ACTIONS = ['discard', 'riichi', 'chi', 'pon', 'kan', 'added', 'kita', 'ron', 'tsumo'] as const;
export type SoundAction = typeof SOUND_ACTIONS[number];

/** The sound of the move a step shows. A riichi sounds with its discard, since the table announces it with that
 *  discard; a double ron sounds once. Draws, a hand's end and the standings are silent. */
export function stepSound(steps: readonly TableState[], at: number): SoundAction | null {
  const st = steps[at];
  switch (st.kind) {
    case 'discard': return at > 0 && steps[at - 1].kind === 'riichi' ? 'riichi' : 'discard';
    case 'call':
      // An added kan extends an existing pon. The other kans add a new group.
      if (st.word === 'kan') {
        const seat = st.actor!;
        return steps[at - 1].melds[seat].length === st.melds[seat].length ? 'added' : 'kan';
      }
      return st.word === 'chi' || st.word === 'pon' ? st.word : null;
    case 'kita': return 'kita';
    case 'declare': return st.word === 'ron' || st.word === 'tsumo' ? st.word : null;
    default: return null;
  }
}

/** What the page has heard on its table's socket. `baseline` is how many events the game had when this connection's
 *  first state came, or null until that state comes. Events before it happened while the page was away (opening,
 *  reloading or reconnecting), so they stay silent. `since` is the view the connection was first seen with: a new
 *  connection takes its baseline from the next view, not the one left over from the old connection. */
export interface Heard {
  connection: number;
  baseline: number | null;
  since: object | null;
}

export function hear(heard: Heard | null, connection: number, view: { events: readonly unknown[] } | null): Heard {
  if (heard === null) return { connection, baseline: view === null ? null : view.events.length, since: view };
  if (connection !== heard.connection) return { connection, baseline: null, since: view };
  if (heard.baseline === null && view !== null && view !== heard.since) return { connection, baseline: view.events.length, since: view };
  return heard;
}

/** The sound due as the table goes from step `before` to step `at`: the new step's own, if its event came on this
 *  connection. The first step a page shows is silent, and so is a step back (a refused discard taken off the table). */
export function soundDue(steps: readonly TableState[], before: number | null, at: number, baseline: number | null): SoundAction | null {
  if (before === null || baseline === null || at <= before || at < 0) return null;
  return steps[at].at >= baseline ? stepSound(steps, at) : null;
}
