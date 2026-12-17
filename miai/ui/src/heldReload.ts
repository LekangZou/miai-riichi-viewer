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
/** A page reloaded because its contract changed under a seated player keeps its table on screen until its room answers.
 *
 * Before that reload the room socket (`openReconnectingSocket` in api.ts) has the new entry's bundles cached and calls
 * `holdReload`, which keeps what the table looks like: its markup, the stylesheets it is drawn with and <html>'s own
 * style (the canvas's scale). The reloaded
 * entry paints that copy, inert, in place of its own page until the room answers:
 * - `HELD_RELOAD_BEFORE_PAINT`, at the top of <head>, marks <html> held and links the old stylesheets ahead of the new
 *   entry's own, so they block the first paint as the entry's do;
 * - `HELD_TABLE_BEFORE_PAINT`, at the top of <body>, puts the copy in before the page's root, which chrome.css hides.
 * The page releases the hold when its table shows (`useTableShown`), when an attempt to connect fails, or when the room
 * is gone, and on any failure before that: a render failure (`PageRoot`), an uncaught error or unhandled rejection
 * (`mountPage`), or a script or stylesheet of the entry that fails to load (`HELD_TABLE_BEFORE_PAINT`, since no page
 * code may run then). The copy and the old stylesheets go with it, and the page shows what it really is. A click on the copy reaches nothing and the pointer says the
 * page is busy. An ordinary load is never held.
 *
 * A move the player made that the server has not yet taken (`usePendingAction`) is kept with the hold, and the
 * reloaded page sends it once if its decision still stands. */

import { HELD_MOVE_KEY, HELD_RELOAD_KEY, SNAPSHOT_ID } from './heldReloadScripts.js';

interface HeldTable {
  path: string;
  html: string;
  styles: string[];
  /** <html>'s own style: the canvas's scale (`CanvasFrame`), which the copy is drawn at. */
  rootStyle: string;
}

export interface HeldMove<T, M> {
  decisionKey: string;
  value: T;
  move: M;
}

/** Called just before the reload: the reloaded page shows the table as it is now until its own answers. */
export function holdReload(): void {
  const held: HeldTable = {
    path: window.location.pathname,
    html: document.getElementById('root')?.innerHTML ?? '',
    styles: Array.from(document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'), link => link.href),
    rootStyle: document.documentElement.style.cssText,
  };
  try {
    sessionStorage.setItem(HELD_RELOAD_KEY, JSON.stringify(held));
  } catch {
    // A table too large for session storage reloads as an ordinary load.
  }
}

/** The room has answered, or will not soon: the page shows itself and the kept copy goes. */
export function releaseHeldReload(): void {
  if (document.documentElement.dataset.held === undefined) return;
  delete document.documentElement.dataset.held;
  document.getElementById(SNAPSHOT_ID)?.remove();
  for (const link of document.querySelectorAll('link[data-held]')) link.remove();
}

/** The move pending at this page's current decision, kept for a reload (null when there is none). */
export function keepHeldMove<T, M>(move: HeldMove<T, M> | null): void {
  try {
    if (move === null) sessionStorage.removeItem(HELD_MOVE_KEY);
    else sessionStorage.setItem(HELD_MOVE_KEY, JSON.stringify({ path: window.location.pathname, ...move }));
  } catch {
    // Without session storage there is no reload to keep it for.
  }
}

/** The move a held reload kept for this page, once; an ordinary load has none. */
export function takeHeldMove<T, M>(): HeldMove<T, M> | null {
  try {
    const kept = sessionStorage.getItem(HELD_MOVE_KEY);
    sessionStorage.removeItem(HELD_MOVE_KEY);
    if (kept === null || document.documentElement.dataset.held === undefined) return null;
    const { path, ...move } = JSON.parse(kept) as HeldMove<T, M> & { path: string };
    return path === window.location.pathname ? move : null;
  } catch {
    return null;
  }
}
