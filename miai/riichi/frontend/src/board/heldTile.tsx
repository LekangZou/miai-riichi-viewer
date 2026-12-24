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
import { Tile } from './Tile';

interface Press<T> { id: number; key: string | null; of: T }

/** Pieces picked by touch: a press holds the piece under the finger, sliding holds the one it slides to, letting go picks
 *  it, and letting go off them picks nothing. A piece names itself in `data-hold`, empty where it cannot be picked; the
 *  finger is on it up to `reach` px outside its box. `held` is the piece now under the finger, and `onHeld` hears of each.
 *  A press belongs to what the pieces stood for as it began, `of`: where that has changed, it holds and picks nothing. */
export function useHeld<T>(props: { of: T; reach: { x: number; y: number }; pick: (key: string) => void; onHeld?: (key: string | null) => void }) {
  const [press, setPress] = React.useState<Press<T> | null>(null);
  const under = (e: React.PointerEvent<HTMLElement>): string | null => {
    const box = e.currentTarget;
    const scale = box.getBoundingClientRect().width / box.offsetWidth;
    let nearest: string | null = null;
    let least = Infinity;
    for (const piece of box.querySelectorAll<HTMLElement>('[data-hold]')) {
      const rect = piece.getBoundingClientRect();
      const x = Math.max(rect.left - e.clientX, e.clientX - rect.right, 0) / scale;
      const y = Math.max(rect.top - e.clientY, e.clientY - rect.bottom, 0) / scale;
      if (x > props.reach.x || y > props.reach.y || x + y >= least) continue;
      least = x + y;
      nearest = piece.dataset.hold!;
    }
    return nearest || null;
  };
  const hold = (next: Press<T> | null) => { setPress(next); props.onHeld?.(next?.key ?? null); };
  return {
    held: press !== null && press.of === props.of ? press.key : null,
    handlers: {
      onPointerDown: (e: React.PointerEvent<HTMLElement>) => {
        const key = under(e);
        if (key === null || press !== null || e.button !== 0) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        hold({ id: e.pointerId, key, of: props.of });
      },
      onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
        if (press?.id !== e.pointerId) return;
        const key = under(e);
        if (key !== press.key) hold({ ...press, key });
      },
      onPointerUp: (e: React.PointerEvent<HTMLElement>) => {
        if (press?.id !== e.pointerId) return;
        const key = under(e);
        hold(null);
        if (key !== null && press.of === props.of) props.pick(key);
      },
      onPointerCancel: (e: React.PointerEvent<HTMLElement>) => { if (press?.id === e.pointerId) hold(null); },
      onContextMenu: (e: React.MouseEvent) => { e.preventDefault(); e.stopPropagation(); },
    },
  };
}

/** A held piece's own click: a finger's follows its press, which has picked already; a keyboard's has none before it. */
export const byKeyboard = (run: () => void) => (e: React.MouseEvent) => { if (e.detail === 0) run(); };

/** The tile under the finger, twice the hand's, over the place it stands at. */
export function HeldTile(props: { name: string }): JSX.Element {
  return <span className="held-tile" aria-hidden="true"><Tile name={props.name} size="held" /></span>;
}
