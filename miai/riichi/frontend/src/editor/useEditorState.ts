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
import { inHand, nextFocus } from './frame';
import type { Target } from './frame';
import { viewOf } from './record';
import type { Position } from './record';

interface Moment { p: Position; focus: Target | null; hand: string[] | null }

/** Keep the edited record, frame and displayed hand order together through edits, undo and redo. */
export function useEditorState(initial: Position) {
  const [p, setP] = React.useState(initial);
  // Undo and redo: each step the position before an edit and the place it touched, where the frame goes back to.
  const [past, setPast] = React.useState<Moment[]>([]);
  const [future, setFuture] = React.useState<Moment[]>([]);
  const merging = React.useRef<string | null>(null);
  const [selected, select] = React.useState<Target | null>(null);
  const [handOrder, setHandOrder] = React.useState<string[] | null>(null);
  const displayed = handOrder ?? viewOf(p).hand;
  const setSelected = (target: Target | null) => {
    select(target);
    if (!inHand(target)) setHandOrder(null);
  };
  // A rewind or a tile that could not be entered, until the frame moves on.
  const [notice, setNotice] = React.useState<string | null>(null);
  // R1: one frame. Where the person put it, else home: the first empty place, then the play's next discard.
  const focus = React.useMemo(() => selected ?? nextFocus(p), [p, selected]);
  const edit = (next: Position, then: Target | null, options: { notice?: string | null; merge?: string } = {}) => {
    setSelected(then);
    if (next === p || (next.events === p.events && next.mode === p.mode && next.east === p.east && next.seat === p.seat)) return false;
    // Keystrokes in one field are one step.
    if (options.merge === undefined || merging.current !== options.merge) setPast(h => [...h.slice(-99), { p, focus, hand: handOrder }]);
    merging.current = options.merge ?? null;
    setFuture([]);
    setP(next);
    setNotice(options.notice ?? null);
    return true;
  };
  const undo = () => {
    const last = past[past.length - 1];
    if (last === undefined) return;
    setPast(h => h.slice(0, -1));
    setFuture(f => [...f, { p, focus, hand: handOrder }]);
    setP(last.p);
    setSelected(last.focus);
    setHandOrder(last.hand);
    merging.current = null;
    setNotice(null);
  };
  const redo = () => {
    const next = future[future.length - 1];
    if (next === undefined) return;
    setFuture(f => f.slice(0, -1));
    setPast(h => [...h, { p, focus, hand: handOrder }]);
    setP(next.p);
    setSelected(next.focus);
    setHandOrder(next.hand);
    merging.current = null;
    setNotice(null);
  };
  return { p, focus, selected, setSelected, displayed, setHandOrder, notice, setNotice, edit, undo, redo,
    canUndo: past.length > 0, canRedo: future.length > 0 };
}
