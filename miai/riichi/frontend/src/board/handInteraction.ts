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
import { optionKey } from '../review/analysis.js';
import type { MjaiEvent, ReviewDecision } from '../review/review.js';
import { sortTiles } from './tiles.js';

export interface HandSlot { name: string; drawn: boolean; gap?: boolean }
export interface ReviewHover { key: string; slot?: number; event?: MjaiEvent }
export interface ClickedDiscard { index: number | null; pai: string; at: number }

/** The live discard each tile can play: drawn and held copies, and red and plain fives, stay distinct. */
export function discardSlots(slots: readonly HandSlot[], options: readonly MjaiEvent[]): (number | undefined)[] {
  return slots.map(slot => {
    const index = slot.gap ? -1 : options.findIndex(e => e.type === 'dahai' && e.pai === slot.name
      && Boolean(e.tsumogiri) === slot.drawn);
    return index < 0 ? undefined : index;
  });
}

/** The clicked copy's place, only on the immediately following discard of that same tile. */
export function clickedGap(clicked: ClickedDiscard | null, gap: number | null, pai: string, at: number): number | null {
  return clicked !== null && clicked.pai === pai && at > clicked.at && at <= clicked.at + 2 ? clicked.index : gap;
}

/** The viewer's concealed tiles as their line shows them, `null` at the place a discard left open on its step (`gap`):
 * sorted, or in the order they came (replay's `hands`: the deal as dealt, each draw at the end, each tile played taken
 * out where it lay). Only the order changes: every tile is still the same move. */
export function handLine(tiles: readonly string[], sorted: boolean, gap: number | null): (string | null)[] {
  const line: (string | null)[] = sorted ? sortTiles(tiles) : [...tiles];
  if (gap !== null) line.splice(gap, 0, null);
  return line;
}

/** One copy for a discard, the exact multiset consumed by a call. */
function moveSlots(slots: HandSlot[], event: MjaiEvent): number[] | null {
  if (event.type === 'dahai') {
    const i = slots.findIndex(s => !s.gap && s.name === event.pai && s.drawn === Boolean(event.tsumogiri));
    return i < 0 ? null : [i];
  }
  const needed = event.type === 'kakan' ? [event.pai!] : [...(event.consumed ?? [])];
  const used: number[] = [];
  for (const pai of needed) {
    const i = slots.findIndex((s, j) => !s.gap && s.name === pai && !used.includes(j));
    if (i < 0) return null;
    used.push(i);
  }
  return used;
}

export function slotsForMove(slots: HandSlot[], event: MjaiEvent): number[] {
  const indices = moveSlots(slots, event);
  if (indices === null) throw new Error(`Move ${event.type} needs tiles absent from the hand.`);
  return indices;
}

export function hoveredSlots(slots: HandSlot[], decision: ReviewDecision | null, hover: ReviewHover | null): number[] {
  if (hover === null) return [];
  if (hover.slot !== undefined) return [hover.slot];
  const event = hover.event ?? decision?.options.find(o => optionKey(o.event) === hover.key)?.event;
  if (event) return moveSlots(slots, event) ?? [];
  // A defence row can outlast its tile, and has no discard option off a decision.
  const i = slots.findIndex(s => !s.gap && s.name === hover.key);
  return i < 0 ? [] : [i];
}
