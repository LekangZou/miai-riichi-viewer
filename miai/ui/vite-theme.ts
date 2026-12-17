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
import { buildSync } from 'esbuild';
import { fileURLToPath } from 'node:url';
import type { Plugin } from 'vite';
import { HELD_RELOAD_BEFORE_PAINT, HELD_TABLE_BEFORE_PAINT } from './src/heldReloadScripts.js';
import { THEME_BEFORE_PAINT } from './src/theme.js';

/** Puts the remembered colours on <html> before the first paint: a classic
 * script at the top of <head> in every game's index.html (src/theme.ts). */
export function themeBeforePaint(): Plugin {
  return {
    name: 'miai-theme-before-paint',
    transformIndexHtml: () => [{ tag: 'script', children: THEME_BEFORE_PAINT, injectTo: 'head-prepend' }],
  };
}

/** A page reloaded under a seated player shows the table it had until its room answers (src/heldReload.ts). */
export function heldReloadBeforePaint(): Plugin {
  return {
    name: 'miai-held-reload-before-paint',
    transformIndexHtml: () => [
      { tag: 'script', children: HELD_RELOAD_BEFORE_PAINT, injectTo: 'head-prepend' },
      { tag: 'script', children: HELD_TABLE_BEFORE_PAINT, injectTo: 'body-prepend' },
    ],
  };
}

/** Bundle the provider's pure language selection into the head, before content or module loading. */
export function languageBeforePaint(): Plugin {
  const script = buildSync({
    stdin: {
      contents: "import { pageLanguage } from './src/i18n.ts'; document.documentElement.lang = pageLanguage();",
      resolveDir: fileURLToPath(new URL('.', import.meta.url)),
    },
    bundle: true, format: 'iife', minify: true, write: false,
  }).outputFiles[0].text;
  return {
    name: 'miai-language-before-paint',
    transformIndexHtml: () => [{ tag: 'script', children: script, injectTo: 'head-prepend' }],
  };
}
