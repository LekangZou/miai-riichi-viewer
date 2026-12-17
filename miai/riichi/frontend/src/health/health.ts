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
/** What GET /api/health says (the health watcher's `HealthPayload`, miai/watch/wire.py), and what the pages make of
 * it: each function's state now, null with no word of it, and one character a slot, oldest first; whether the report
 * button can reach anyone. */

import type { HealthPayload } from '../../../../ui/src/generated/healthContract.js';

export type { HealthPayload };

/** The functions this game's pages read. */
export const FUNCTION_KEYS = ['analysis', 'majsoul', 'tenhou', 'tables', 'api'] as const;
export type FunctionKey = (typeof FUNCTION_KEYS)[number];
export type HealthState = NonNullable<HealthPayload['functions'][string]['state']>;

const SLOT_STATES: Readonly<Record<string, HealthState | null>> = { n: 'normal', d: 'degraded', x: 'down', '-': null };
const ORDER: readonly HealthState[] = ['down', 'degraded', 'normal'];

/** The strip draws half hours: 288 slots do not fit a phone, and any slot's trouble shows in its half hour. */
export const SLOTS_PER_CELL = 6;

export interface Cell {
  start: number;
  end: number;
  state: HealthState | null;
}

/** The slots as half hours ending now, each as bad as its worst slot. */
export function stripCells(slots: string, now: number, slotSeconds: number): Cell[] {
  const count = Math.floor(slots.length / SLOTS_PER_CELL);
  const end = Math.ceil(now / slotSeconds) * slotSeconds;
  const span = SLOTS_PER_CELL * slotSeconds;
  return Array.from({ length: count }, (_, index) => {
    const offset = slots.length - (count - index) * SLOTS_PER_CELL;
    const states = [...slots.slice(offset, offset + SLOTS_PER_CELL)].map(letter => SLOT_STATES[letter]);
    return {
      start: end - (count - index) * span,
      end: end - (count - index - 1) * span,
      state: ORDER.find(state => states.includes(state)) ?? null,
    };
  });
}

/** The cells worth saying in words: runs of one state that is not normal, oldest first. */
export function troubles(cells: readonly Cell[]): Cell[] {
  const runs: Cell[] = [];
  for (const cell of cells) {
    if (cell.state === null || cell.state === 'normal') continue;
    const last = runs[runs.length - 1];
    if (last !== undefined && last.state === cell.state && last.end === cell.start) last.end = cell.end;
    else runs.push({ ...cell });
  }
  return runs;
}

export const REVIEW_NOTICES = ['noticeAnalysis', 'noticeBoth', 'noticeLinks', 'noticeMajsoul', 'noticeTenhou'] as const;
export type NoticeKey = typeof REVIEW_NOTICES[number] | 'noticeTables';

/** The one notice a home tab shows: what is down there and what to use instead; null while nothing there is down. */
export function noticeFor(health: HealthPayload | null, tab: 'play' | 'review'): NoticeKey | null {
  if (health === null) return null;
  const down = (key: FunctionKey): boolean => health.functions[key].state === 'down';
  if (down('analysis') && down('tables')) return 'noticeBoth';
  if (tab === 'play') return down('tables') ? 'noticeTables' : null;
  if (down('analysis')) return 'noticeAnalysis';
  if (down('majsoul')) return down('tenhou') ? 'noticeLinks' : 'noticeMajsoul';
  return down('tenhou') ? 'noticeTenhou' : null;
}
