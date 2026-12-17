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
import type { MjaiEvent } from '../review/review.js';
import { EMPTY, HIDDEN } from '../board/tiles.js';
import type { EditSources } from './sources.js';

/** Acceptance snapshots always express scores after payment. */
export function payments(events: MjaiEvent[]) {
  const scores = [...events[1].scores!];
  for (const e of events) if (e.type === 'reach_accepted') {
    scores[e.actor!] -= 1000;
    e.scores = [...scores];
  }
}

function declaredDiscard(events: MjaiEvent[], at: number): boolean {
  const actor = events[at].actor;
  for (let i = at - 1; i >= 2; i--) {
    if (events[i].actor !== actor) continue;
    if (events[i].type === 'reach') return true;
    if (['dahai', 'tsumo'].includes(events[i].type)) break;
  }
  return false;
}

/** Append the pending riichi acceptance when play continues past the declaration discard. */
export function acceptDiscard(events: MjaiEvent[]) {
  const at = events.map(e => e.type).lastIndexOf('dahai');
  if (at < 0 || !declaredDiscard(events, at) || events.slice(at + 1).some(e => e.type === 'reach_accepted')) return;
  events.push({ type: 'reach_accepted', actor: events[at].actor });
}

/** Continue from the actual tail. Chi and pon lead straight to the discard. */
export function beginTurn(edit: EditSources, actor: number) {
  const events = edit.events;
  acceptDiscard(events);
  const last = [...events].reverse().find(e => !['reach_accepted', 'dora'].includes(e.type))!;
  if (['tsumo', 'reach', 'chi', 'pon'].includes(last.type)) return;
  revealOutstanding(events, ['ankan']);
  events.push({ type: 'tsumo', actor, pai: HIDDEN });
  if (actor === edit.position.seat) edit.drawn = EMPTY;
}

/** Append an empty indicator for each kan of the requested kinds whose reveal is still due. */
export function revealOutstanding(events: MjaiEvent[], kinds: string[]) {
  const outstanding: string[] = [];
  for (const event of events) {
    if (['ankan', 'daiminkan', 'kakan'].includes(event.type)) outstanding.push(event.type);
    if (event.type === 'dora') {
      const closed = outstanding.indexOf('ankan');
      outstanding.splice(closed < 0 ? 0 : closed, 1);
    }
  }
  for (const kan of outstanding) if (kinds.includes(kan)) events.push({ type: 'dora', dora_marker: EMPTY });
}
