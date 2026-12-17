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
import { createRoot } from 'react-dom/client';
import { releaseHeldReload } from './heldReload';
import { PageRoot } from './PageRoot';
import { listenForProblems } from './problems';

/** A game's entry: its app in the page's `#root`, under `PageRoot` and React's strict mode. The tab's uncaught errors
 * and unhandled rejections are reported from then on, and release a held reload's table. */
export function mountPage(app: React.ReactNode): void {
  listenForProblems(window);
  // A page reloaded for a new contract that fails before its table shows lets the held table go (heldReload.ts).
  window.addEventListener('error', releaseHeldReload);
  window.addEventListener('unhandledrejection', releaseHeldReload);
  const container = document.getElementById('root');
  if (container === null) throw new Error('#root element missing from index.html');
  createRoot(container).render(
    <React.StrictMode>
      <PageRoot>{app}</PageRoot>
    </React.StrictMode>,
  );
}
