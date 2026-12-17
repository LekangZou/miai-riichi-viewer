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

import type { HandCellProps } from './cards';
import { HeldHand, withSavedHand, type CardOrder, type HandCard } from './heldHand';
import { useStrings } from './language';
import { chromeStrings } from './strings';

/* ============== The hero's hand: one order, an optional sort ============== */

export interface HeldHandView {
  /** The hand left to right: sorted while Sort is on, the player's own
   * arrangement once it is off. */
  cards: readonly HandCard[];
  /** Sort on (the default) keeps the hand in the game's sorted order. */
  sortOn: boolean;
  /** Turning Sort on sorts the hand; turning it off keeps it as it is. */
  setSortOn: (next: boolean) => void;
  /** Sort off only: move the card `id` to position `to`. */
  move: (id: string, to: number) => void;
  /** Mark the cards just played, so exactly those leave the hand. */
  markSpent: (ids: Iterable<string>) => void;
}

export interface HeldHandOptions {
  /** Storage namespace, e.g. "guandan". */
  app: string;
  /** Identifies the live hand; a new key deals a new hand. Null keeps the
   * hand in memory only: pass it for replays and debug samples, which must
   * never overwrite the one saved live hand. */
  handKey: string | null;
  /** The faces the server says the hero holds. */
  faces: readonly string[];
  /** The game's sorted order. */
  order: CardOrder;
}

function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Private windows and blocked storage: the hand still works in memory.
  }
}

/** Live hands kept per app: enough for every table a player has open. */
const SAVED_HANDS = 8;

/** Saved hands by hand key, oldest first; empty when unreadable. */
function readHands(storageKey: string): Record<string, unknown> {
  const raw = readStorage(storageKey);
  if (raw === null) return {};
  try {
    const saved = JSON.parse(raw) as unknown;
    return saved !== null && typeof saved === 'object' && !Array.isArray(saved)
      ? saved as Record<string, unknown>
      : {};
  } catch {
    return {};
  }
}

function loadHand(storageKey: string, handKey: string | null): HeldHand | null {
  if (handKey === null) return null;
  return HeldHand.fromJSON(readHands(storageKey)[handKey]);
}

interface HandState {
  handKey: string | null;
  facesKey: string;
  hand: HeldHand;
}

export function useHeldHand(options: HeldHandOptions): HeldHandView {
  const { app, handKey, faces, order } = options;
  const sortKey = `${app}:handSort`;
  const handStorageKey = `${app}:heldHands`;
  const facesKey = faces.join('|');
  const [sortOn, setSortOnState] = React.useState<boolean>(() => readStorage(sortKey) !== 'off');
  const [state, setState] = React.useState<HandState>(() => ({
    handKey,
    facesKey,
    hand: (loadHand(handStorageKey, handKey) ?? HeldHand.deal(faces)).synced(faces),
  }));

  // A new hand, or the server's hand changed: re-derive while rendering (the
  // React pattern for state that follows props), so no frame ever shows the
  // hand out of step with the server.
  let current = state;
  if (state.handKey !== handKey || state.facesKey !== facesKey) {
    const base = state.handKey === handKey
      ? state.hand
      : loadHand(handStorageKey, handKey) ?? HeldHand.deal(faces);
    current = { handKey, facesKey, hand: base.synced(faces) };
    setState(current);
  }

  React.useEffect(() => {
    if (current.handKey === null) return;
    const hands = withSavedHand(readHands(handStorageKey), current.handKey, current.hand, SAVED_HANDS);
    writeStorage(handStorageKey, JSON.stringify(hands));
  }, [handStorageKey, current.handKey, current.hand]);

  const shown = sortOn ? current.hand.sorted(order) : current.hand;

  return {
    cards: shown.cards,
    sortOn,
    setSortOn: next => {
      // One order: turning Sort off keeps exactly what is on screen.
      setState({ ...current, hand: shown });
      setSortOnState(next);
      writeStorage(sortKey, next ? 'on' : 'off');
    },
    move: (id, to) => {
      if (sortOn) throw new Error('Cannot rearrange a sorted hand; turn Sort off first.');
      setState({ ...current, hand: current.hand.moved(id, to) });
    },
    markSpent: ids => {
      setState({ ...current, hand: current.hand.withSpent(ids) });
    },
  };
}

export interface HandSortToggleProps {
  sortOn: boolean;
  onChange: (next: boolean) => void;
}

/** The Sort switch, just left of the hero's first card (render it inside the
 * hand grid). */
export function HandSortToggle(props: HandSortToggleProps): JSX.Element {
  const t = useStrings(chromeStrings);
  return (
    <label
      className="hand-sort-toggle"
      title={props.sortOn ? t.sortOffHint : undefined}
    >
      <span className="hand-sort-label">{t.sort}</span>
      <input
        type="checkbox"
        checked={props.sortOn}
        onChange={event => props.onChange(event.target.checked)}
      />
      <span className="hand-sort-switch" aria-hidden="true" />
    </label>
  );
}

/* ============== Dragging cards along the fan ============== */

/** Screen pixels a press must travel before the card follows it. A finger
 * wobbles further than a mouse, so touch needs more before a tap turns into
 * a drag. */
const DRAG_THRESHOLD_PX = { mouse: 6, touch: 10 } as const;

interface DragState {
  from: number;
  to: number;
  /** Horizontal offset in canvas px (the canvas is CSS-scaled). */
  dx: number;
  /** One fan step in canvas px. */
  cell: number;
}

/** The frame right after a drop: the dropped card, now in its new slot,
 * starts from exactly where the pointer released it and glides into place;
 * every other card is already where the drag preview put it. */
interface SettleState {
  index: number;
  dx: number;
  dy: number;
}

/** How far the dragged card lifts while it follows the pointer. */
const DRAG_LIFT_PX = -12;

type DragCellProps = Pick<HandCellProps, 'className' | 'style' | 'onPointerDown' | 'onClickCapture'>;

export interface HandDrag {
  /** Attach to the `.hand-grid` the cells live in. */
  gridRef: React.RefObject<HTMLDivElement>;
  /** Extra props for the cell at fan position `index`. */
  cellProps: (index: number) => DragCellProps;
}

export interface HandDragOptions {
  /** Sort off and a live hand. */
  enabled: boolean;
  count: number;
  /** The card at fan position `from` was dropped at position `to`. */
  onDrop: (from: number, to: number) => void;
}

/** The drag gesture over a fanned hand. It works in fan positions because
 * that is what the pointer sees; the caller turns the dropped position back
 * into a card. */
export function useHandDrag(options: HandDragOptions): HandDrag {
  const gridRef = React.useRef<HTMLDivElement>(null);
  const [drag, setDrag] = React.useState<DragState | null>(null);
  const [settle, setSettle] = React.useState<SettleState | null>(null);
  const suppressClick = React.useRef(false);

  // The settle frame is painted with transitions off; two frames later the
  // offset is released and the dropped card transitions into its slot.
  React.useEffect(() => {
    if (settle === null) return undefined;
    let second = 0;
    const first = window.requestAnimationFrame(() => {
      second = window.requestAnimationFrame(() => setSettle(null));
    });
    return () => {
      window.cancelAnimationFrame(first);
      window.cancelAnimationFrame(second);
    };
  }, [settle]);
  const latest = React.useRef(options);
  latest.current = options;

  function startPress(index: number, event: React.PointerEvent<HTMLDivElement>): void {
    const grid = gridRef.current;
    if (!latest.current.enabled || grid === null || event.button !== 0) return;
    const rect = grid.getBoundingClientRect();
    const scale = grid.offsetWidth > 0 ? rect.width / grid.offsetWidth : 1;
    const cell = parseFloat(getComputedStyle(grid).getPropertyValue('--card-cell-w')) || 36;
    const pointerId = event.pointerId;
    const startX = event.clientX;
    const threshold = event.pointerType === 'mouse' ? DRAG_THRESHOLD_PX.mouse : DRAG_THRESHOLD_PX.touch;
    let state: DragState | null = null;

    const onMove = (moveEvent: PointerEvent): void => {
      if (moveEvent.pointerId !== pointerId) return;
      if (state === null && Math.abs(moveEvent.clientX - startX) < threshold) return;
      const dx = (moveEvent.clientX - startX) / scale;
      const last = latest.current.count - 1;
      const to = Math.min(last, Math.max(0, index + Math.round(dx / cell)));
      state = { from: index, to, dx, cell };
      setDrag(state);
      moveEvent.preventDefault();
    };
    const stop = (endEvent: PointerEvent, commit: boolean): void => {
      if (endEvent.pointerId !== pointerId) return;
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onCancel);
      if (state === null) return;
      setDrag(null);
      const { from, to, dx } = state;
      const moved = commit && from !== to && to < latest.current.count;
      if (moved) {
        // The click that ends a real move must not also toggle the card's
        // selection. A press that wobbled but left the card in its slot is
        // still a tap, and selects or deselects the card as usual.
        suppressClick.current = true;
        window.setTimeout(() => { suppressClick.current = false; }, 0);
      }
      // Hand the card over in place: in its landing slot (or back home when
      // the drop is cancelled), offset by however far the pointer left it
      // from that slot. These updates commit as one render.
      const landing = moved ? to : from;
      setSettle({ index: landing, dx: dx - (landing - from) * state.cell, dy: DRAG_LIFT_PX });
      if (moved) latest.current.onDrop(from, to);
    };
    const onUp = (endEvent: PointerEvent): void => stop(endEvent, true);
    const onCancel = (endEvent: PointerEvent): void => stop(endEvent, false);
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onCancel);
  }

  function cellProps(index: number): DragCellProps {
    if (!options.enabled) return {};
    const onClickCapture = (event: React.MouseEvent<HTMLDivElement>): void => {
      if (!suppressClick.current) return;
      event.stopPropagation();
      event.preventDefault();
    };
    const onPointerDown = (event: React.PointerEvent<HTMLDivElement>): void => startPress(index, event);
    if (settle !== null) {
      // No transitions this frame: the neighbours are already in their new
      // slots, and the dropped card must start from the release point.
      const transform = index === settle.index ? `translate(${settle.dx}px, ${settle.dy}px)` : 'none';
      return {
        className: `hand-cell-draggable hand-cell-settling${index === settle.index ? ' hand-cell-dragged' : ''}`,
        style: { transform },
        onPointerDown,
        onClickCapture,
      };
    }
    if (drag === null) return { className: 'hand-cell-draggable', onPointerDown, onClickCapture };
    // While dragging, every cell carries an explicit transform: the dragged
    // card follows the pointer, the cards it passes slide one cell to open its
    // landing slot, and the rest hold still (overriding the hover spread).
    let transform = 'none';
    let className = 'hand-cell-draggable';
    if (index === drag.from) {
      transform = `translate(${drag.dx}px, ${DRAG_LIFT_PX}px)`;
      className += ' hand-cell-dragged';
    } else if (drag.from < drag.to && index > drag.from && index <= drag.to) {
      transform = 'translateX(calc(-1 * var(--card-cell-w)))';
    } else if (drag.from > drag.to && index >= drag.to && index < drag.from) {
      transform = 'translateX(var(--card-cell-w))';
    }
    return { className, style: { transform }, onPointerDown, onClickCapture };
  }

  return { gridRef, cellProps };
}
