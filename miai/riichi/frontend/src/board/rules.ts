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
/** Rules used by the three-player and four-player tables. */
export type Players = 3 | 4;

export interface TableRules {
  players: number;
  /** Every tile kind in play, plain fives only: three players play without 2m to 8m. */
  kinds: readonly string[];
  /** The red fives, one of each. */
  reds: readonly string[];
  /** Tiles of the whole set. */
  tiles: number;
  /** Whether the next seat may chi. */
  chi: boolean;
  /** Whether a North may be set aside for a replacement draw. */
  kita: boolean;
  /** Tiles still to draw that a riichi needs after the declarer's own draw. */
  riichiLeft: number;
  /** The points in play: every seat's opening score together. */
  points: number;
}

const SUITS = ['m', 'p', 's'] as const;
const HONOURS = ['E', 'S', 'W', 'N', 'P', 'F', 'C'] as const;
const numbers = (suit: string, from: readonly number[]) => from.map(n => `${n}${suit}`);
const ALL = [1, 2, 3, 4, 5, 6, 7, 8, 9];

const FOUR: TableRules = {
  players: 4,
  kinds: [...SUITS.flatMap(suit => numbers(suit, ALL)), ...HONOURS],
  reds: ['5mr', '5pr', '5sr'],
  tiles: 136,
  chi: true,
  kita: false,
  riichiLeft: 4,
  points: 100000,
};

const THREE: TableRules = {
  players: 3,
  kinds: [...numbers('m', [1, 9]), ...numbers('p', ALL), ...numbers('s', ALL), ...HONOURS],
  reds: ['5pr', '5sr'],
  tiles: 108,
  chi: false,
  kita: true,
  riichiLeft: 3,
  points: 105000,
};

const RULES: Readonly<Record<number, TableRules>> = { 3: THREE, 4: FOUR };

/** The rules of a table of `players` seats. */
export function rulesFor(players: number): TableRules {
  return RULES[players];
}

/** Tiles left to draw once every seat holds its thirteen: the set less its dead wall of fourteen. */
export const liveWall = (rules: TableRules): number => rules.tiles - 14 - 13 * rules.players;

/** How many copies of a tile the set holds: one red five, three plain fives beside one, four of any other kind in
 *  play, none of a kind out of play. */
export function copiesOf(rules: TableRules, pai: string): number {
  if (rules.reds.includes(pai)) return 1;
  if (!rules.kinds.includes(pai)) return 0;
  return rules.reds.includes(`${pai}r`) ? 3 : 4;
}
