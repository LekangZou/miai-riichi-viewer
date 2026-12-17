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
/** Tile names as the review's events write them, and their order in a hand. */

const SUITS = 'mps';
const HONOURS = 'ESWNPFC';

export type Suit = 'm' | 'p' | 's';
export type Honour = 'E' | 'S' | 'W' | 'N' | 'P' | 'F' | 'C';

/** What a tile name says, for naming it in words: a numbered tile, or an honour. */
export type TileParts =
  | { kind: 'number'; number: number; suit: Suit; red: boolean }
  | { kind: 'honour'; honour: Honour };

export function tileParts(name: string): TileParts {
  if (name.length === 1 && HONOURS.includes(name)) return { kind: 'honour', honour: name as Honour };
  const m = name.match(/^([1-9])([mps])(r?)$/);
  if (m === null || (m[3] === 'r' && m[1] !== '5')) throw new Error(`Not a tile name: ${name}`);
  return { kind: 'number', number: Number(m[1]), suit: m[2] as Suit, red: m[3] === 'r' };
}

/** The plain tile a red five is, for counting and matching kinds. */
export function kindOf(name: string): string {
  return name.endsWith('r') ? name.slice(0, 2) : name;
}

/** A tile the viewer cannot see: another seat's concealed tile or draw at a live table. */
export const HIDDEN = '?';

/** An editor place still waiting for its tile. */
export const EMPTY = '';

/** Sort key: man, pin, sou by number (a red five just after its plain fives), then the honours, hidden tiles last. */
export function sortKey(name: string): number {
  // A hidden tile, and the editor's tile still to choose (''), sort after every face.
  if (name === HIDDEN || name === '') return 400;
  const honour = HONOURS.indexOf(name);
  if (honour >= 0) return 300 + honour;
  const suit = SUITS.indexOf(name[1]);
  return suit * 100 + Number(name[0]) * 10 + (name.endsWith('r') ? 5 : 0);
}

export function sortTiles(tiles: readonly string[]): string[] {
  return [...tiles].sort((a, b) => sortKey(a) - sortKey(b));
}

/** Remove one copy of `name` from `tiles` (exactly that tile: a red five is not a plain five). */
export function removeTile(tiles: string[], name: string): void {
  const at = tiles.indexOf(name);
  if (at < 0) throw new Error(`No ${name} in ${tiles.join(' ')}`);
  tiles.splice(at, 1);
}

/** Remove `name` from a hand the viewer may not see: that tile where the hand shows it, else one hidden tile. */
export function removePlayed(tiles: string[], name: string): void {
  removeTile(tiles, tiles.includes(name) || !tiles.includes(HIDDEN) ? name : HIDDEN);
}
