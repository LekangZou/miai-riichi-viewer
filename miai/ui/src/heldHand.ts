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
/** The hero's hand as card objects.
 *
 * Every card the hero holds is a `HandCard` with an identity that lasts as
 * long as the card stays in the hand. Identical faces are real in Miai games
 * (Guan Dan plays two decks; Dou Dizhu repeats ranks), so the identity is the
 * face plus a copy number that is never reused within a hand. Everything the
 * table does with the hand — selection, dragging, sorting, playing — refers
 * to cards by that identity, never by where they currently sit.
 *
 * `HeldHand` is the one ordered list of those cards. It is immutable: every
 * operation returns a new hand, which is what React state wants. */

export class HandCard {
  /** Stable for as long as the card stays in the hand. */
  readonly id: string;

  constructor(readonly face: string, readonly copy: number) {
    if (!face) throw new Error('A hand card needs a face.');
    if (!Number.isInteger(copy) || copy < 0) throw new Error(`Bad copy number ${copy} for ${face}.`);
    this.id = `${face}#${copy}`;
  }
}

/** A game's sort: how two cards compare when the hand is sorted. */
export type CardOrder = (a: HandCard, b: HandCard) => number;

/** Sort cards the way `faces` lists them (a server hand that is already in
 * the game's sorted order); identical faces keep their copy order. */
export function faceOrder(faces: readonly string[]): CardOrder {
  const position = new Map<string, number>();
  faces.forEach((face, index) => {
    if (!position.has(face)) position.set(face, index);
  });
  const of = (card: HandCard): number => {
    const index = position.get(card.face);
    if (index === undefined) throw new Error(`Card ${card.face} is not in the sorted hand.`);
    return index;
  };
  return (a, b) => of(a) - of(b) || a.copy - b.copy;
}

/** The saved hands with `hand` stored under `handKey` as the newest entry,
 * keeping only the newest `limit`: one per live table, so several tables
 * open in separate tabs never overwrite each other's arrangement. */
export function withSavedHand(
  saved: Readonly<Record<string, unknown>>,
  handKey: string,
  hand: HeldHand,
  limit: number,
): Record<string, unknown> {
  const next: Record<string, unknown> = { ...saved };
  delete next[handKey];
  next[handKey] = hand.toJSON();
  const keys = Object.keys(next);
  for (const key of keys.slice(0, Math.max(0, keys.length - limit))) delete next[key];
  return next;
}

interface HeldHandJson {
  cards: [string, number][];
  nextCopy: Record<string, number>;
  spent: string[];
}

function countFaces(faces: Iterable<string>): Map<string, number> {
  const counts = new Map<string, number>();
  for (const face of faces) counts.set(face, (counts.get(face) ?? 0) + 1);
  return counts;
}

export class HeldHand {
  private constructor(
    /** The one order of the hand, left to right. */
    readonly cards: readonly HandCard[],
    /** Next unused copy number per face: identities are never reused. */
    private readonly nextCopy: ReadonlyMap<string, number>,
    /** Cards the hero has just played, until the server confirms they left. */
    private readonly spent: ReadonlySet<string>,
  ) {}

  /** A fresh hand, in the order the faces are given. */
  static deal(faces: readonly string[]): HeldHand {
    const nextCopy = new Map<string, number>();
    const cards = faces.map(face => {
      const copy = nextCopy.get(face) ?? 0;
      nextCopy.set(face, copy + 1);
      return new HandCard(face, copy);
    });
    return new HeldHand(cards, nextCopy, new Set());
  }

  /** The hand the server says the hero holds, keeping every card that is
   * still held exactly where it is.
   *
   * A face held fewer times than before loses the cards marked spent first
   * (the ones actually played), then the right-most copies. Faces held more
   * times than before arrive as new cards on the right (the Dou Dizhu
   * bottom, a received tribute or return). */
  synced(faces: readonly string[]): HeldHand {
    const want = countFaces(faces);
    const have = countFaces(this.cards.map(card => card.face));
    const drop = new Set<string>();
    for (const [face, held] of have) {
      const surplus = held - (want.get(face) ?? 0);
      if (surplus <= 0) continue;
      const copies = this.cards.filter(card => card.face === face);
      const spentFirst = [
        ...copies.filter(card => this.spent.has(card.id)),
        ...copies.filter(card => !this.spent.has(card.id)).reverse(),
      ];
      for (const card of spentFirst.slice(0, surplus)) drop.add(card.id);
    }
    const kept = this.cards.filter(card => !drop.has(card.id));
    const keptCount = countFaces(kept.map(card => card.face));
    const nextCopy = new Map(this.nextCopy);
    const added: HandCard[] = [];
    for (const face of faces) {
      const count = keptCount.get(face) ?? 0;
      if (count >= (want.get(face) ?? 0)) continue;
      keptCount.set(face, count + 1);
      const copy = nextCopy.get(face) ?? 0;
      nextCopy.set(face, copy + 1);
      added.push(new HandCard(face, copy));
    }
    if (drop.size === 0 && added.length === 0) return this;
    const spent = new Set([...this.spent].filter(id => !drop.has(id)));
    return new HeldHand([...kept, ...added], nextCopy, spent);
  }

  /** The same cards in the game's sorted order. */
  sorted(order: CardOrder): HeldHand {
    return new HeldHand([...this.cards].sort(order), this.nextCopy, this.spent);
  }

  /** The card `id` moved so it lands at position `to`. */
  moved(id: string, to: number): HeldHand {
    const from = this.indexOf(id);
    if (to < 0 || to >= this.cards.length) {
      throw new Error(`Cannot move ${id} to position ${to} in a hand of ${this.cards.length}.`);
    }
    const cards = [...this.cards];
    const [card] = cards.splice(from, 1);
    cards.splice(to, 0, card);
    return new HeldHand(cards, this.nextCopy, this.spent);
  }

  /** Mark the cards just played, so the server's smaller hand removes exactly
   * these copies (and leaves their identical twins where they are). */
  withSpent(ids: Iterable<string>): HeldHand {
    const spent = new Set(this.spent);
    for (const id of ids) {
      this.indexOf(id);
      spent.add(id);
    }
    return new HeldHand(this.cards, this.nextCopy, spent);
  }

  indexOf(id: string): number {
    const index = this.cards.findIndex(card => card.id === id);
    if (index < 0) throw new Error(`Card ${id} is not in the hand.`);
    return index;
  }

  toJSON(): HeldHandJson {
    return {
      cards: this.cards.map(card => [card.face, card.copy]),
      nextCopy: Object.fromEntries(this.nextCopy),
      spent: [...this.spent],
    };
  }

  /** A hand saved by `toJSON`; null when the value is not one. */
  static fromJSON(value: unknown): HeldHand | null {
    const json = value as Partial<HeldHandJson> | null;
    if (json === null || typeof json !== 'object' || !Array.isArray(json.cards)
        || typeof json.nextCopy !== 'object' || json.nextCopy === null || !Array.isArray(json.spent)) {
      return null;
    }
    try {
      const cards = json.cards.map(([face, copy]) => {
        if (typeof face !== 'string') throw new Error(`Bad saved face ${String(face)}.`);
        return new HandCard(face, copy);
      });
      if (new Set(cards.map(card => card.id)).size !== cards.length) return null;
      // Every counter must be one the hand could have written: a bad one
      // would only fail later, when that face is dealt a new copy.
      const nextCopy = new Map<string, number>();
      for (const [face, copy] of Object.entries(json.nextCopy as Record<string, unknown>)) {
        if (typeof copy !== 'number' || !Number.isInteger(copy) || copy < 0) return null;
        nextCopy.set(face, copy);
      }
      for (const card of cards) {
        if (card.copy >= (nextCopy.get(card.face) ?? 0)) return null;
      }
      const held = new Set(cards.map(card => card.id));
      return new HeldHand(cards, nextCopy, new Set(json.spent.filter(id => held.has(id))));
    } catch {
      return null;
    }
  }
}
