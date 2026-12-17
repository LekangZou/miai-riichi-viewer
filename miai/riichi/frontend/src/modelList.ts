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
/** One catalog per table size, shared by Settings, review and play. Rows retain their original
 *  request indices even when a view orders the standard bots first or filters by role. */

import type { BotAddress, BotSlot, Comparison, ModelRole } from './desktop';
import type { RiichiStrings } from './i18n/index.js';
import { modeName, modesFor, STYLE_LETTERS } from './review/review';
import type { Players, ReviewMode } from './review/review';

export const EXTERNAL_MODE = 'custom' as const;

export type ModelRow =
  | { slot: { protocol: 'integrated' }; mode: ReviewMode; index: number; roles: ModelRole[] }
  | { slot: (BotAddress & { model: string }) | { protocol: 'mikiri'; model: string }; mode: null; index: number; roles: ModelRole[] };

export function modelDetails(row: ModelRow, t: RiichiStrings): [string, string] {
  if (row.mode !== null) return [`Miai ${STYLE_LETTERS[row.mode]}`, row.mode === 'human' ? t.modeHuman : modeName(t, row.mode)];
  const { slot } = row;
  return slot.protocol === 'mikiri' ? [`Miai ${slot.model}`, 'Mikiri'] : [slot.model, `${slot.host}:${slot.port}`];
}

export function sameSlot(a: BotSlot, b: BotSlot): boolean {
  if (a.protocol === 'integrated' || b.protocol === 'integrated') return a.protocol === b.protocol;
  if (a.protocol === 'mikiri' || b.protocol === 'mikiri') return a.protocol === b.protocol && a.model === b.model;
  return a.host === b.host && a.port === b.port && a.model === b.model;
}

export function standardRows(players: Players): ModelRow[] {
  return modesFor(players).map((mode, index) => ({ slot: { protocol: 'integrated' }, mode, index, roles: ['review', 'play'] }));
}

export function modelRows(items: readonly Comparison[], players: Players): ModelRow[] {
  const rows: ModelRow[] = [];
  for (const mode of modesFor(players)) {
    const index = items.findIndex(item => item.slot.protocol === 'integrated' && item.mode === mode);
    if (index >= 0) rows.push({ slot: { protocol: 'integrated' }, mode, index, roles: items[index].roles });
  }
  items.forEach(({ slot, roles }, index) => {
    if (slot.protocol !== 'integrated' && !rows.some(each => sameSlot(each.slot, slot))) {
      rows.push({ slot, mode: null, index, roles });
    }
  });
  return rows;
}

export function rowsFor(rows: readonly ModelRow[], role: ModelRole): ModelRow[] {
  return rows.filter(row => row.roles.includes(role));
}

/** The name a model goes by in reviews: Miai by its mode's letter, a remote model by its name, with its address when
 *  another model of the size has the same name. */
export function reviewName(rows: readonly ModelRow[], row: ModelRow): string {
  if (row.mode !== null) return `Miai ${STYLE_LETTERS[row.mode]}`;
  const { slot } = row;
  if (slot.protocol === 'mikiri') return `Miai ${slot.model}`;
  const shared = rows.some(other => other !== row && other.mode === null && other.slot.model === slot.model);
  return shared ? `${slot.model} ${slot.host}:${slot.port}` : slot.model;
}

/** A row's key, the same wherever the row is drawn: Miai's by its mode, a remote model's by its address and name. */
export function rowKey(row: ModelRow): string {
  const { slot } = row;
  if (slot.protocol === 'mikiri') return `mikiri:${slot.model}`;
  return slot.protocol === 'integrated' ? `miai:${row.mode}` : `${slot.host}:${slot.port}:${slot.model}`;
}

/** The list without a row's model. */
export function withoutRow(items: readonly Comparison[], row: ModelRow): Comparison[] {
  return items.filter(item => !sameSlot(item.slot, row.slot));
}

/** The list with the models a MIAI Remote address serves added as rows, one entry each with what it can do; a model
 *  already a row is not added again. Also says how many were added. */
export function withServed(items: readonly Comparison[], address: BotAddress, models: readonly { model: string; roles: ModelRole[] }[]): { items: Comparison[]; added: number } {
  const fresh = models.filter(({ model }) => !items.some(item => sameSlot(item.slot, { ...address, model })));
  return {
    items: [...items, ...fresh.map(({ model, roles }) => ({ label: model, mode: EXTERNAL_MODE, slot: { ...address, model }, roles }))],
    added: fresh.length,
  };
}
