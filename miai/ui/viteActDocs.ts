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
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import type { Plugin } from 'vite';

const SWAGGER_DIST = path.dirname(createRequire(import.meta.url).resolve('swagger-ui-dist/package.json'));
const SWAGGER_FILES = ['swagger-ui-bundle.js', 'swagger-ui.css'];

/** Every game's `/api/act/docs` (miai/server/inference.py, `SWAGGER_UI`) loads swagger-ui from the site's own assets,
 * at a path named by its release, never from a CDN: the build emits the pinned swagger-ui-dist there, and the dev
 * server serves it from the package. */
export function actDocsAssets(): Plugin {
  const { version } = JSON.parse(fs.readFileSync(path.join(SWAGGER_DIST, 'package.json'), 'utf8')) as { version: string };
  const base = `assets/swagger-ui-${version}`;
  return {
    name: 'miai-act-docs-assets',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const name = req.url?.startsWith(`/${base}/`) ? req.url.slice(base.length + 2) : null;
        if (name === null || !SWAGGER_FILES.includes(name)) {
          next();
          return;
        }
        res.setHeader('Content-Type', name.endsWith('.css') ? 'text/css' : 'text/javascript');
        res.end(fs.readFileSync(path.join(SWAGGER_DIST, name)));
      });
    },
    generateBundle() {
      for (const name of SWAGGER_FILES) {
        this.emitFile({ type: 'asset', fileName: `${base}/${name}`, source: fs.readFileSync(path.join(SWAGGER_DIST, name)) });
      }
    },
  };
}
