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
/** The held reload's before-paint scripts (heldReload.ts): kept apart from the page code, which needs the DOM, so
 * that the build's own configuration (`vite-theme.ts`) can inline them. */

export const HELD_RELOAD_KEY = 'miai-held-reload';
export const HELD_MOVE_KEY = 'miai-held-move';
export const SNAPSHOT_ID = 'miai-held-table';

export const HELD_RELOAD_BEFORE_PAINT =
  `try { var held = JSON.parse(sessionStorage.getItem('${HELD_RELOAD_KEY}') || 'null'); ` +
  `if (held !== null && held.path === location.pathname) { document.documentElement.dataset.held = ''; ` +
  `document.documentElement.style.cssText = held.rootStyle; ` +
  `held.styles.forEach(function (href) { var link = document.createElement('link'); link.rel = 'stylesheet'; ` +
  `link.href = href; link.dataset.held = ''; document.write(link.outerHTML); }); } ` +
  `else sessionStorage.removeItem('${HELD_RELOAD_KEY}'); } catch (error) {}`;

const RELEASE =
  `delete document.documentElement.dataset.held; var copy = document.getElementById('${SNAPSHOT_ID}'); ` +
  `if (copy) copy.remove(); document.querySelectorAll('link[data-held]').forEach(function (link) { link.remove(); });`;

export const HELD_TABLE_BEFORE_PAINT =
  `try { if (document.documentElement.dataset.held !== undefined) { ` +
  `var held = JSON.parse(sessionStorage.getItem('${HELD_RELOAD_KEY}')); sessionStorage.removeItem('${HELD_RELOAD_KEY}'); ` +
  `var table = document.createElement('div'); table.id = '${SNAPSHOT_ID}'; table.inert = true; table.innerHTML = held.html; ` +
  `document.body.appendChild(table); ` +
  // A script or stylesheet of the entry that fails to load may leave no page code to release the hold.
  `window.addEventListener('error', function (event) { var source = event.target; ` +
  `if (source && (source.tagName === 'SCRIPT' || source.tagName === 'LINK')) { ${RELEASE} } }, true); } } ` +
  `catch (error) { ${RELEASE} }`;
