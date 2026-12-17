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
/** Day and night colours, shared by every Miai game site. Day is the
 * default; the turned-up corner (ThemeCorner in chrome.tsx) switches and
 * remembers the choice in a `.miai.moe` cookie, so one pick covers every
 * game. Night is `data-theme="night"` on <html>; tokens.css gives every
 * palette colour its night value there.
 *
 * Pure TypeScript (no React) so node test scripts and the Vite configs can
 * import it. */

import { choiceCookie, readCookie } from './cookie.js';

export const THEMES = ['day', 'night'] as const;
export type Theme = (typeof THEMES)[number];

export type ThemeChoice = Theme | 'system';
export const SYSTEM_DARK = '(prefers-color-scheme: dark)';

export const THEME_COOKIE = 'miai_theme';

/** The saved preference is independent of the current device colours. */
export function readChosenTheme(cookie: string): ThemeChoice {
  const value = readCookie(cookie, THEME_COOKIE);
  return value === 'night' || value === 'system' ? value : 'day';
}

/** The `document.cookie` assignment that remembers `theme` on `hostname`. */
export function chosenThemeCookie(theme: ThemeChoice, hostname: string, secure: boolean): string {
  return choiceCookie(THEME_COOKIE, theme, hostname, secure);
}

/** The classic script every game's index.html runs first in <head>
 * (themeBeforePaint in vite-theme.ts puts it there), so a night page never
 * paints a day frame first. It must agree with readChosenTheme; theme.test.ts
 * runs it against the same cookies. */
export const THEME_BEFORE_PAINT =
  `if (/(?:^|;)\\s*${THEME_COOKIE}=night\\s*(?:;|$)/.test(document.cookie) || ` +
  `(/(?:^|;)\\s*${THEME_COOKIE}=system\\s*(?:;|$)/.test(document.cookie) && matchMedia('${SYSTEM_DARK}').matches)) ` +
  `document.documentElement.dataset.theme = 'night';`;
