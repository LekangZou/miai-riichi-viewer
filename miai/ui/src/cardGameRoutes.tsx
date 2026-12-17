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
import type React from 'react';
import { navigate, type RouteTable } from './router.js';

type Page<P> = React.ComponentType<P & { navigate: (path: string) => void }>;
type LazyPage<P> = React.LazyExoticComponent<Page<P>>;

/** A card game's pages: home and room come with the app, the others are chunks of their own (`React.lazy`). */
export interface CardGamePages {
  Home: Page<object>;
  Room: Page<{ code: string }>;
  /** The debug page carries its sample views. */
  Debug: LazyPage<object>;
  Changelog: LazyPage<object>;
  /** The operator stats page and its charts, reached by its address only. */
  Stats: LazyPage<object>;
  /** A finished hand by its permanent id. */
  Replay: LazyPage<{ handId: string }>;
}

/** The addresses Dou Dizhu and Guan Dan answer: `/debug`, `/changelog`, `/stats`, `/replay/<hand id>`,
 *  `/room/<code>` (any case, shown upper-case) and the home at every other path. */
export function cardGameRoutes(pages: CardGamePages): RouteTable {
  const { Home, Room, Debug, Changelog, Stats, Replay } = pages;
  return {
    routes: [
      { pattern: '/debug', path: /^\/debug\/?$/, lazy: true, page: () => <Debug navigate={navigate} /> },
      { pattern: '/changelog', path: /^\/changelog\/?$/, lazy: true, page: () => <Changelog navigate={navigate} /> },
      { pattern: '/stats', path: /^\/stats\/?$/, lazy: true, page: () => <Stats navigate={navigate} /> },
      {
        pattern: '/replay/:hand',
        path: /^\/replay\/([A-Za-z0-9_-]{1,64})\/?$/,
        lazy: true,
        page: ([handId]) => <Replay handId={handId} navigate={navigate} />,
      },
      {
        pattern: '/room/:code',
        path: /^\/room\/([A-Z0-9]{6})\/?$/i,
        lazy: false,
        page: ([code]) => <Room code={code.toUpperCase()} navigate={navigate} />,
      },
    ],
    fallback: () => <Home navigate={navigate} />,
  };
}
