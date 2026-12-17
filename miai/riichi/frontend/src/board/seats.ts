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
/** Where each seat sits around the table: four places, the viewer below, then right, across and left in seat order.
 *  A three-player table keeps the four places and leaves seat 3's empty all game, as Tenhou does: from seat 0 the place
 *  left is empty, from seat 1 the place across, from seat 2 the place right. The winds move with the deal; the places
 *  do not. */

export const BOTTOM = 0;
export const RIGHT = 1;
export const ACROSS = 2;
export const LEFT = 3;

/** The table's place of `seat` as `from` sees it: BOTTOM, RIGHT, ACROSS or LEFT. */
export function placeOf(seat: number, from: number): number {
  return (seat - from + 4) % 4;
}

/** The seats of a table of `players`, 0 first. */
export function seatsOf(players: number): number[] {
  return Array.from({ length: players }, (_, seat) => seat);
}

/** A seat's wind from the dealer: 0 East, 1 South, 2 West, 3 North. */
export function windOf(seat: number, dealer: number, players: number): number {
  return (seat - dealer + players) % players;
}

/** The seats in the order a game ends them: by score, equal scores to the seat nearer the first dealer, as Tenhou,
 * Mahjong Soul and the server's book place them. */
export function finalOrder(scores: readonly number[], events: readonly { type: string; oya?: number; kyoku?: number }[]): number[] {
  const players = scores.length;
  const first = events.find(e => e.type === 'start_kyoku');
  const dealer = first ? (((first.oya ?? 0) - ((first.kyoku ?? 1) - 1)) % players + players) % players : 0;
  const after = (s: number) => (s - dealer + players) % players;
  return seatsOf(players).sort((a, b) => scores[b] - scores[a] || after(a) - after(b));
}
