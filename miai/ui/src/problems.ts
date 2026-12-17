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
/** Problems a page meets, sent to its server at once so the maintainers hear of them (miai/server/page_problems.py).

A page never invents a value it did not get: an unexpected value is shown as unavailable in its own place
(`<Unavailable>`), a panel that fails to render is contained by its own boundary (`<PanelBoundary>`), and each is
reported, as are the page boundary's render failures, uncaught errors and unhandled rejections. Each problem is sent
once per page load (its kind, message and top stack frame), fire and forget: reporting never throws, never shows
anything and never reloads the page, whatever the server answers. A report holds the game's route pattern, never the
address itself, and the build that met it. */

import { sendPageProblem } from './api.js';
import type { PageProblem } from './generated/sharedContract.js';
import { matchRoute, type RouteTable } from './router.js';

export type { PageProblem };
export type PageProblemKind = PageProblem['kind'];

const MESSAGE_CAP = 2000;
const STACK_CAP = 8000;
/** The route pattern reported where no route of the game's table matches: the table's fallback page. */
export const FALLBACK_ROUTE = '*';
/** Before the game's route table is known. */
export const UNROUTED = '';

let routes: RouteTable | null = null;
const sent = new Set<string>();

/** The route table whose patterns reports name: the shared `Router` follows the one it shows. */
export function followRoutes(table: RouteTable): void {
  routes = table;
}

/** The pattern of the route `path` opens in the followed table: never the path itself. */
export function routePattern(path: string): string {
  if (routes === null) return UNROUTED;
  return matchRoute(routes, path)?.route.pattern ?? FALLBACK_ROUTE;
}

function build(): string {
  return globalThis.document?.querySelector?.<HTMLMetaElement>('meta[name="miai-build"]')?.content ?? '';
}

function topFrame(stack: string): string {
  return stack.split('\n').map(line => line.trim()).find(line => line.startsWith('at ') || line.includes('@')) ?? '';
}

function send(kind: PageProblemKind, message: string, stack: string, componentStack: string): void {
  try {
    const signature = `${kind}\n${message}\n${topFrame(stack)}`;
    if (sent.has(signature)) return;
    sent.add(signature);
    const problem: PageProblem = {
      kind,
      route: routePattern(globalThis.location?.pathname ?? ''),
      build: build(),
      message: message.slice(0, MESSAGE_CAP),
      stack: stack.slice(0, STACK_CAP),
      component_stack: componentStack.slice(0, STACK_CAP),
    };
    sendPageProblem(problem);
  } catch {
    // Reporting a problem never becomes one.
  }
}

/** Sends one problem, once per page load. `error`, when it is an Error, gives the stack; without one there is none (the
 * reporter's own frames would name only itself), and the server names the component or the page instead. Never throws. */
export function reportProblem(kind: PageProblemKind, message: string, error?: unknown, componentStack = ''): void {
  try {
    const stack = error instanceof Error ? error.stack ?? '' : '';
    send(kind, message, stack, componentStack);
  } catch {
    // Reporting a problem never becomes one.
  }
}

/** A thrown value in words: an error's name and message, anything else as JSON. */
export function describeError(reason: unknown): string {
  if (reason instanceof Error) return `${reason.name}: ${reason.message}`;
  try {
    return typeof reason === 'string' ? reason : JSON.stringify(reason) ?? String(reason);
  } catch {
    return String(reason);
  }
}

let listening = false;

/** Reports every uncaught error and unhandled rejection of this tab, once installed. */
export function listenForProblems(target: Pick<Window, 'addEventListener'>): void {
  if (listening) return;
  listening = true;
  target.addEventListener('error', (event: ErrorEvent) => {
    if (event.error instanceof Error) send('error', describeError(event.error), event.error.stack ?? '', '');
    // A script of another origin's, or a thrown non-error: where it was thrown is all there is.
    else send('error', event.message, `${event.filename}:${event.lineno}:${event.colno}`, '');
  });
  target.addEventListener('unhandledrejection', (event: PromiseRejectionEvent) => {
    const reason: unknown = event.reason;
    send('rejection', describeError(reason), reason instanceof Error ? reason.stack ?? '' : '', '');
  });
}
