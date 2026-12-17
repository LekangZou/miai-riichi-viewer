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
import { EMPTY, viewOf } from './record.js';
import type { Position } from './record.js';
import { isEmptyAt, drawVisible, lastLying, nextDiscarder } from './view.js';

/** A place on the table: a tile of the hand, the draw, an indicator, a step of the play (a discard lying in its river,
 *  or the meld a step made), or the "?" where the play goes on. */
export type Target =
  | { kind: 'hand'; index: number }
  | { kind: 'drawn' }
  | { kind: 'dora'; index: number }
  | { kind: 'step'; k: number }
  | { kind: 'next' };
export const sameTarget = (a: Target | null, b: Target | null) => a !== null && b !== null && JSON.stringify(a) === JSON.stringify(b);
/** Where the play ends: the "?" where it goes on. */
export const newest = (): Target => ({ kind: 'next' });

/** Where the frame goes when the person has put it nowhere: the table's places first (the indicators, a closed kan to
 *  choose), then where the play ends. The hand is the person's to fill where they choose; the frame keeps to it while
 *  they do (`frameAfter`). */
export function nextFocus(p: Position): Target {
  const position = viewOf(p);
  if (position.doras.includes(EMPTY)) return { kind: 'dora', index: position.doras.indexOf(EMPTY) };
  const kan = position.play.findIndex(step => (step.kind === 'discard' || step.kind === 'ankan') && step.pai === EMPTY);
  if (kan >= 0) return { kind: 'step', k: kan };
  return { kind: 'next' };
}

/** Advance within the displayed hand, including holes left by deletion. */
export function frameAfter(q: Position, target: Target, wasEmpty: boolean, hand: readonly string[]): Target | null {
  const position = viewOf(q);
  if (target.kind === 'hand' || target.kind === 'drawn') {
    const hasDraw = drawVisible(q);
    const slots = hasDraw ? [...hand, position.drawn] : hand;
    const current = target.kind === 'drawn' ? hand.length : target.index;
    const place = (i: number): Target => i === hand.length ? { kind: 'drawn' } : { kind: 'hand', index: i };
    for (let offset = 1; offset <= slots.length; offset++) {
      const i = (current + offset) % slots.length;
      if (slots[i] === EMPTY) return place(i);
    }
    return current + 1 < slots.length ? place(current + 1) : null;
  }
  if (!wasEmpty) {
    if (target.kind === 'step' && target.k === position.play.length - 1 && lastLying(q) === target.k) return { kind: 'next' };
    return target;
  }
  if (target.kind === 'dora') return position.doras.includes(EMPTY) ? { kind: 'dora', index: position.doras.indexOf(EMPTY) } : null;
  return target.kind === 'next' ? target : null;
}

/** Where the frame goes a go-round back or on: the same seat's discard before or after the framed one (a called one at
 *  its meld), on past its last to the "?" when the play goes on there; from the "?", its seat's last discard; from the
 *  hand, its draw or an indicator, the seat's own first or last discard. Null where there is none. */
export function turnStepOf(p: Position, from: Target, by: 1 | -1): Target | null {
  const { play } = viewOf(p);
  const discards = (seat: number) => play.map((step, k) => ({ step, k })).filter(({ step }) => step.kind === 'discard' && step.seat === seat).map(({ k }) => k);
  if (from.kind === 'next') {
    const own = discards(nextDiscarder(p));
    return by < 0 && own.length > 0 ? { kind: 'step', k: own[own.length - 1] } : null;
  }
  if (from.kind !== 'step' || play[from.k]?.kind !== 'discard') {
    const own = discards(p.seat);
    if (own.length === 0) return by > 0 ? { kind: 'next' } : null;
    return { kind: 'step', k: by > 0 ? own[0] : own[own.length - 1] };
  }
  const seat = play[from.k].seat;
  const own = discards(seat);
  const at = own.indexOf(from.k) + by;
  if (at >= 0 && at < own.length) return { kind: 'step', k: own[at] };
  return by > 0 && nextDiscarder(p) === seat ? { kind: 'next' } : null;
}

export function placesOf(p: Position): Target[] {
  const position = viewOf(p);
  return [
    ...position.doras.map((_, index): Target => ({ kind: 'dora', index })),
    ...position.hand.map((_, index): Target => ({ kind: 'hand', index })),
    ...(drawVisible(p) ? [{ kind: 'drawn' } as Target] : []),
    ...position.play.flatMap((step, k): Target[] => (step.kind === 'discard' || step.kind === 'ankan' ? [{ kind: 'step', k }] : [])),
    { kind: 'next' } as Target,
  ];
}

/** Navigation follows visible slots. The trailing discard prompt is an insertion point, never a missing fact. */
export function frameStops(p: Position, focus: Target, displayed: readonly string[]) {
  const places = placesOf(p);
  const at = places.findIndex(target => sameTarget(focus, target));
  const river = places.filter(target => target.kind === 'step' || target.kind === 'next');
  const gap = (target: Target) => target.kind === 'hand' ? displayed[target.index] === EMPTY
    : target.kind !== 'next' && isEmptyAt(p, target);
  return {
    first: river[0], last: river[river.length - 1],
    back: places[at - 1], on: places[at + 1],
    before: places.slice(0, at).reverse().find(gap), after: places.slice(at + 1).find(gap),
  };
}

/** Whether the frame is on a hand slot or the draw, where the hand keeps its displayed order. */
export const inHand = (target: Target | null) => target?.kind === 'hand' || target?.kind === 'drawn';

/** The record orders its hand by tile. A framed hand uses the slots on the board. */
export function recordTarget(p: Position, target: Target, displayed: readonly string[]): Target {
  if (target.kind !== 'hand') return target;
  const pai = displayed[target.index];
  let copy = displayed.slice(0, target.index).filter(tile => tile === pai).length;
  return { kind: 'hand', index: viewOf(p).hand.findIndex(tile => tile === pai && copy-- === 0) };
}

/** Replace one displayed tile in place, closing its slot when an excess tile was removed. */
export function replacedSlot(displayed: readonly string[], index: number, pai: string, count: number): string[] {
  const hand = [...displayed];
  hand.splice(index, 1, ...(count < hand.length ? [] : [pai]));
  return hand;
}
