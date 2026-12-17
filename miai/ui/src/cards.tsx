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
import React from 'react';

/** Suits shared by every Miai card game. Jokers carry no suit. */
export type Suit = 'S' | 'H' | 'D' | 'C';

export const SUIT_GLYPH: Record<Suit, string> = {
  S: '♠',
  H: '♥',
  D: '♦',
  C: '♣',
};

export const RED_SUITS: ReadonlySet<string> = new Set(['H', 'D']);

export function suitGlyph(suit: string): string {
  const glyph = SUIT_GLYPH[suit as Suit];
  if (!glyph) throw new Error(`Unknown suit ${suit}`);
  return glyph;
}

export function isRedSuit(suit: string): boolean {
  return RED_SUITS.has(suit);
}

export interface FaceDownCardProps {
  faceDown: true;
  /** Accessible name; defaults to "hidden card". */
  ariaLabel?: string;
}

export interface FaceUpCardProps {
  faceDown?: false;
  /** Corner-index rank label as rendered ('A', 'T', or a joker star…). */
  rank: string;
  /** Suit pip; omit/null for suitless cards (jokers) — no pip is drawn. */
  suit?: Suit | null;
  /** Corner-index colour override; defaults to the suit's colour
   * (red for ♥/♦), black otherwise. */
  red?: boolean;
  /** Game-specific face variants appended after the suit class,
   * e.g. ['joker-card', 'joker-red']. */
  extraClasses?: string[];
  onClick?: () => void;
  disabled?: boolean;
  /** legal === false renders the dimmed card-illegal treatment. */
  legal?: boolean;
  selected?: boolean;
  /** Accessible name, e.g. "A of S". */
  ariaLabel?: string;
}

export type PlayingCardProps = FaceDownCardProps | FaceUpCardProps;

/**
 * A single 72×96 playing card with a top-left corner index (rank +
 * suit pip), or a solid back when face-down. Clickable cards render as
 * a real <button>; static cards as a <div>. Styling lives in
 * @miai/ui/cards.css under `.card`.
 *
 * Real playing cards place the index in the corner so fanned hands stay
 * readable when only a thin slice of each card is visible; we adopt the
 * same convention so the rank + pip stay inside the leftmost grid cell
 * even when the next card overlaps.
 */
export function PlayingCard(props: PlayingCardProps): JSX.Element {
  if (props.faceDown) {
    return (
      <div
        className="card card-back-solid"
        aria-label={props.ariaLabel ?? 'hidden card'}
      />
    );
  }
  const red = props.red ?? (props.suit != null && RED_SUITS.has(props.suit));
  const classes = [
    'card',
    red ? 'suit-red' : 'suit-black',
    ...(props.extraClasses ?? []),
    props.onClick ? 'card-clickable' : '',
    props.selected ? 'card-selected' : '',
    props.legal === false ? 'card-illegal' : '',
    props.disabled ? 'card-disabled' : '',
  ].filter(Boolean).join(' ');
  const inner = (
    <span className="card-index">
      <span className="card-rank">{props.rank}</span>
      {props.suit != null && <span className="card-suit">{SUIT_GLYPH[props.suit]}</span>}
    </span>
  );
  if (!props.onClick) {
    return (
      <div className={classes} aria-label={props.ariaLabel}>
        {inner}
      </div>
    );
  }
  return (
    <button
      type="button"
      className={classes}
      onClick={props.onClick}
      disabled={props.disabled}
      aria-label={props.ariaLabel}
      aria-pressed={props.selected === undefined ? undefined : props.selected}
    >
      {inner}
    </button>
  );
}

export interface HandCellProps {
  /** 0-based fan position; the cell occupies grid columns
   * `index+1 / span 2` so adjacent cards overlap by one cell. */
  index: number;
  /** Adds `hand-cell-clickable`, enabling the hover fan-spread. */
  clickable?: boolean;
  /** Free-arrangement drag wiring (see useHandDrag): extra classes, the
   * in-flight transform, and the press / click-suppression handlers. */
  className?: string;
  style?: React.CSSProperties;
  onPointerDown?: (event: React.PointerEvent<HTMLDivElement>) => void;
  onClickCapture?: (event: React.MouseEvent<HTMLDivElement>) => void;
  children: React.ReactNode;
}

/**
 * One slot of a fanned single-row hand inside a `.hand-grid` container.
 * The grid container itself stays in the app (its column count is
 * game-specific); this cell encodes the shared 2-col × 3-row overlap
 * geometry.
 */
export function HandCell(props: HandCellProps): JSX.Element {
  const classes = ['hand-cell', props.clickable ? 'hand-cell-clickable' : '', props.className ?? '']
    .filter(Boolean)
    .join(' ');
  return (
    <div
      className={classes}
      style={{ gridColumn: `${props.index + 1} / span 2`, gridRow: '1 / span 3', ...props.style }}
      onPointerDown={props.onPointerDown}
      onClickCapture={props.onClickCapture}
    >
      {props.children}
    </div>
  );
}
