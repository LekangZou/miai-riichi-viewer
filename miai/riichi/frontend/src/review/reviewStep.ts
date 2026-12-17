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
/** A review at one step, read as the table and its panels show a decision there: the review page at each of its steps,
 *  the editor at its analysis's last decision (`DecisionView.tsx` draws it). */

import { attackDecisionAtStep, decisionsByStep, replay, tilesAtStep, viewerHistory } from '../board/replay.js';
import type { Replay, TableState } from '../board/replay.js';
import type { HeldTile, Review, ReviewDecision } from './review.js';

/** A review read once for its steps: its replay, its decisions by step, and the draws and indicators a simulation's
 *  belief supplied (by event). */
export interface ReadReview {
  review: Review;
  view: Replay;
  byStep: Map<number, ReviewDecision>;
  believed: Set<number>;
}

export function readReview(review: Review): ReadReview {
  const view = replay(review.events);
  return { review, view, byStep: decisionsByStep(review.decisions, view.stepAt), believed: believedEvents(review) };
}

/** A simulation's draws and indicators the record never showed, by event index. */
function believedEvents(review: Review): Set<number> {
  const believed = new Set<number>();
  if (!review.branch) return believed;
  let k = 0;
  review.events.forEach((e, i) => {
    if (i < review.branch!.at || (e.type !== 'tsumo' && e.type !== 'dora')) return;
    if (review.branch!.sources[k] !== 'recorded') believed.add(i);
    k += 1;
  });
  return believed;
}

/** What the frame shows of them: the viewer's tile drawn apart, and the hand's indicators turned so far. */
function believedAt(review: Review, believed: Set<number>, st: TableState, viewer: number): { drawn: boolean; doras: boolean[] } | undefined {
  if (believed.size === 0) return undefined;
  let drawn = false;
  const doras: boolean[] = [false];
  let start = st.at;
  while (start > 0 && review.events[start].type !== 'start_kyoku') start -= 1;
  for (let i = start; i <= st.at; i += 1) {
    const e = review.events[i];
    if (e.type === 'dora') doras.push(believed.has(i));
    if (e.type === 'tsumo' && e.actor === viewer) drawn = believed.has(i);
  }
  return { drawn: drawn && st.drawn[viewer] !== null, doras };
}

/** One step of a review as the table and its panels show it: the table, the decision taken there, the one the attack
 *  side keeps (just after the discard, still the decision before it), the tiles' deal-in table, the believed tiles, and
 *  whether the decision is one nothing has answered yet (an edited position's, the game stopping at it). */
export interface DecisionAt {
  review: Review;
  state: TableState;
  decision: ReviewDecision | null;
  attack: ReviewDecision | null;
  tiles: HeldTile[];
  believed: { drawn: boolean; doras: boolean[] } | undefined;
  open: boolean;
}

export function decisionAt(read: ReadReview, index: number): DecisionAt {
  const { review, view, byStep } = read;
  const state = view.steps[index];
  const attack = attackDecisionAtStep(byStep, view.steps, index);
  return {
    review, state, decision: byStep.get(index) ?? null, attack, tiles: tilesAtStep(review.tiles, view, index),
    believed: believedAt(review, read.believed, state, review.seat),
    open: review.edited !== undefined && attack?.at === review.events.length - 1,
  };
}

/** An edited position's analysis as the editor shows it: its review read from its viewing seat's information only (the
 *  editor never shows what the seat could not see, whatever an answer carries), at its last decision. */
export function analysisAt(review: Review): DecisionAt {
  const read = readReview({ ...review, events: viewerHistory(review.events, review.seat) });
  const last = review.decisions[review.decisions.length - 1];
  return decisionAt(read, last === undefined ? read.view.steps.length - 1 : read.view.stepAt[last.at]);
}
