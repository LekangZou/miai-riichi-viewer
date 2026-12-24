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

/** Tiles picked by touch: a press holds the tile under the finger, sliding holds the one it slides to, letting go picks
 *  it, and letting go off the tiles picks nothing. `held` is the tile now under the finger; every tile element names
 *  itself in `data-pai`, and one that cannot be picked leaves it out. */
export function useHeldTile(pick: (pai: string) => void, onHeld: (pai: string | null) => void) {
  const [press, setPress] = React.useState<{ id: number; pai: string | null } | null>(null);
  const under = (e: React.PointerEvent<HTMLElement>) => {
    const tile = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-pai]');
    return tile && e.currentTarget.contains(tile) ? tile.dataset.pai! : null;
  };
  const hold = (next: { id: number; pai: string | null } | null) => { setPress(next); onHeld(next?.pai ?? null); };
  return {
    held: press?.pai ?? null,
    handlers: {
      onPointerDown: (e: React.PointerEvent<HTMLElement>) => {
        const pai = under(e);
        if (pai === null || press !== null || e.button !== 0) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        hold({ id: e.pointerId, pai });
      },
      onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
        if (press?.id !== e.pointerId) return;
        const pai = under(e);
        if (pai !== press.pai) hold({ id: e.pointerId, pai });
      },
      onPointerUp: (e: React.PointerEvent<HTMLElement>) => {
        if (press?.id !== e.pointerId) return;
        const pai = under(e);
        hold(null);
        if (pai !== null) pick(pai);
      },
      onPointerCancel: (e: React.PointerEvent<HTMLElement>) => { if (press?.id === e.pointerId) hold(null); },
      onContextMenu: (e: React.MouseEvent) => e.preventDefault(),
    },
  };
}

/** The tile under the finger, twice the hand's, over the place it stands at. */
export function HeldTile(props: { name: string }): JSX.Element {
  return <span className="held-tile" aria-hidden="true"><Tile name={props.name} size="held" /></span>;
}
