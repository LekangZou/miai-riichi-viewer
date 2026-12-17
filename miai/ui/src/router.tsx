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
import { followRoutes } from './problems.js';

/** Opens `path` in this tab: the address changes and the game's route table shows its page, with no page load. */
export function navigate(path: string): void {
  window.history.pushState({}, '', path);
  window.dispatchEvent(new PopStateEvent('popstate'));
}

/** One address of a game's pages. */
export interface Route {
  /** The address in words, its parameters named (`/p/:code`): what a page problem report names, never the address. */
  pattern: string;
  /** Tested against the whole `location.pathname`; its groups, in order, are the page's parameters. */
  path: RegExp;
  /** The page is a chunk of its own (`React.lazy`): nothing is shown until it has loaded. */
  lazy: boolean;
  /** The page at a path this route matches, from the pattern's groups and the path itself. */
  page: (groups: readonly string[], path: string) => JSX.Element;
}

/** A game's pages by address: the first route whose pattern matches shows its page, every other path the fallback. */
export interface RouteTable {
  routes: readonly Route[];
  fallback: () => JSX.Element;
}

/** The route `path` opens and its pattern's groups, or null where the fallback shows. */
export function matchRoute(table: RouteTable, path: string): { route: Route; groups: string[] } | null {
  for (const route of table.routes) {
    const match = route.path.exec(path);
    if (match !== null) return { route, groups: match.slice(1) };
  }
  return null;
}

/** The page `path` shows: a lazy one inside a Suspense of its own, which shows nothing while the page loads. */
export function pageAt(table: RouteTable, path: string): JSX.Element {
  const found = matchRoute(table, path);
  if (found === null) return table.fallback();
  const page = found.route.page(found.groups, path);
  return found.route.lazy ? <React.Suspense fallback={null}>{page}</React.Suspense> : page;
}

/** The page at this tab's address, following `navigate` and the browser's back and forward. A page keeps its state
 *  across addresses that show it again, unless its route gives it a key. */
export function Router(props: { table: RouteTable }): JSX.Element {
  followRoutes(props.table);
  const [path, setPath] = React.useState(window.location.pathname);
  React.useEffect(() => {
    const follow = () => setPath(window.location.pathname);
    window.addEventListener('popstate', follow);
    return () => window.removeEventListener('popstate', follow);
  }, []);
  return pageAt(props.table, path);
}
