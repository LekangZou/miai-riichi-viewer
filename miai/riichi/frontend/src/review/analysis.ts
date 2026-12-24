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
import type { HeldTile, MjaiEvent, ReviewDecision, ReviewOption } from './review.js';
import { sortKey } from '../board/tiles.js';
import { placeOf } from '../board/seats.js';

/** Absolute scales, shared by the table and its zoom: a full bar always means this chance. */
export const DEFENCE_FULL = .15;
export const ATTACK_FULL = .30;
export const POINT_TIERS = [1000, 2000, 4000, 8000, 12000, 18000];
const UNIT = 10000;
export const sum = (values: readonly number[]): number => values.reduce((a, b) => a + b, 0);
export const barHeight = (chance: number, full: number): number => Math.min(1, chance / full) * 100;

/** A discard's held and drawn copies share a row; distinct ways to call keep their own rows. */
export function optionKey(event: MjaiEvent): string {
  return event.type === 'dahai' ? event.pai! : [event.type, event.pai, event.target, [...(event.consumed ?? [])].sort().join(',')].join(':');
}

export interface AnalysisRow {
  key: string;
  pai?: string;
  option?: ReviewOption;
  p: number;
  /** In column order; a null column is a place nobody sits in (three-player tables). */
  groups: (number[] | null)[];
  total: number;
  pick: boolean;
  played: boolean;
}

/** Merge by odds, including a zero-odds tie's equal mixture. Red fives stay separate. */
export function mergedOptions(decision: ReviewDecision): AnalysisRow[] {
  const kinds = new Map<string, { option: ReviewOption; index: number }[]>();
  decision.options.forEach((option, index) => {
    const key = optionKey(option.event);
    kinds.set(key, [...(kinds.get(key) ?? []), { option, index }]);
  });
  return [...kinds].map(([key, entries]) => {
    const p = sum(entries.map(e => e.option.p));
    const classes = entries[0].option.classes.length === 0 ? [] : Array.from({ length: 18 }, (_, k) => sum(entries.map(e =>
      e.option.classes[k] / UNIT * (p > 0 ? e.option.p / p : 1 / entries.length))));
    const option = entries[0].option;
    return {
      key, option, pai: option.event.type === 'dahai' ? option.event.pai : undefined, p,
      groups: classes.length === 0 ? [] : [classes.slice(0, 6), classes.slice(6, 12), classes.slice(12, 18)], total: sum(classes),
      pick: entries.some(e => e.index === 0), played: entries.some(e => e.index === decision.played),
    };
  });
}

/** A chance by point tier, whichever routes or opponents it came by. */
export const tierSums = (groups: readonly (number[] | null)[]): number[] => {
  const seated = groups.filter((group): group is number[] => group !== null);
  return seated[0].map((_, tier) => sum(seated.map(group => group[tier])));
};

/** The defence columns left, across, right: for each, the index into a tile's per-opponent deal-ins (opponents in turn
 *  order after the viewer), or null for the place nobody sits in. */
export function defenceColumns(viewer: number, players: number): (number | null)[] {
  const columns: (number | null)[] = [null, null, null];
  for (let i = 0; i < players - 1; i++) columns[3 - placeOf((viewer + i + 1) % players, viewer)] = i;
  return columns;
}

/** A discard's chance of dealing in by point tier, to any opponent; null for a move that discards nothing. */
export function dealIn(row: AnalysisRow, tiles: readonly HeldTile[]): number[] | null {
  const tile = tiles.find(held => held.pai === row.pai);
  return tile === undefined ? null : tierSums(tile.seats.map(seat => seat.map(value => value / UNIT)));
}

/** What a discard stands to lose, each tier at its label: the defence panel's order, never shown. A chance under 1%
 *  counts as nothing, so Miai's odds order the safe tiles. */
const risk = (row: AnalysisRow): number => (Math.round(row.total * UNIT) < UNIT / 100 ? 0 : sum(tierSums(row.groups).map((chance, tier) => chance * POINT_TIERS[tier])));

/** Keep the played move in the panel's usual selection. The overflow stays ranked for pointing at any option. */
function rankedPanel(ranked: AnalysisRow[], count: number, side: 'attack' | 'defence'): AnalysisRow[] {
  const visible = ranked.slice(0, count);
  const played = ranked.find(row => row.played);
  if (played && !visible.includes(played)) visible[count - 1] = played;
  if (side === 'attack') visible.sort((a, b) => b.p - a.p);
  return [...visible, ...ranked.filter(row => !visible.includes(row))];
}

/** Miai's choice, the played move, then by Miai's odds: a phone's few rows, the same moves in both panels. */
export function choiceFirst(rows: readonly AnalysisRow[]): AnalysisRow[] {
  return [...rows].sort((a, b) => Number(b.pick) - Number(a.pick) || Number(b.played) - Number(a.played) || b.p - a.p);
}

export function shownRows(rows: AnalysisRow[], count: number, hoverKey: string | undefined): AnalysisRow[] {
  const visible = rows.slice(0, count);
  const pointed = rows.findIndex(row => row.key === hoverKey);
  if (pointed >= count) visible[count - 1] = rows[pointed];
  return visible;
}

export function attackRows(decision: ReviewDecision | null, count: number): AnalysisRow[] {
  if (decision === null) return [];
  const all = mergedOptions(decision);
  return rankedPanel([
    ...all.filter(r => r.p >= .01).sort((a, b) => b.p - a.p),
    ...all.filter(r => r.p < .01).sort((a, b) => b.total - a.total),
  ], count, 'attack');
}

export function defenceRows(tiles: readonly HeldTile[], decision: ReviewDecision | null, count: number,
  columns: readonly (number | null)[]): AnalysisRow[] {
  const options = decision === null ? [] : mergedOptions(decision);
  const discarding = decision?.options.some(o => o.event.type === 'dahai') ?? false;
  const ranked = tiles.map(tile => {
    const option = options.find(o => o.pai === tile.pai);
    const groups = columns.map(entry => entry === null ? null : tile.seats[entry].map(v => v / UNIT));
    return {
      key: tile.pai, pai: tile.pai, p: option?.p ?? 0, groups, total: sum(groups.flatMap(group => group ?? [])),
      pick: discarding && (option?.pick ?? false), played: discarding && (option?.played ?? false),
    };
  }).sort((a, b) => risk(a) - risk(b) || b.p - a.p || sortKey(a.pai!) - sortKey(b.pai!));
  return rankedPanel(ranked, count, 'defence');
}
