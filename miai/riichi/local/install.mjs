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
// Portable installs live in a dedicated writable directory. Stage beside that
// directory, so publishing a verified tree never copies over a running program.
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { copyFile, mkdtemp, readFile, rename, rm, stat } from 'node:fs/promises';
import { basename, dirname, join, relative, resolve } from 'node:path';
import { checkout } from './viewer.mjs';
import { downloadFiles } from './updates.mjs';

const run = promisify(execFile);

export function runtimePaths(platform, resources, appData) {
  const mac = platform === 'darwin';
  return {
    python: join(resources, platform === 'win32' ? 'python/python.exe' : 'python/bin/python3'),
    data: join(appData, 'Miai Riichi Preview', 'Miai'),
    models: join(resources, 'app', 'models'),
    program: resolve(resources, mac ? '../..' : '..'),
  };
}

export async function replaceProgram({ program, python, failure }, next, previous) {
  if (process.platform === 'win32') {
    const work = dirname(next);
    const helper = join(work, 'miai-update.exe');
    await copyFile(join(program, 'resources/miai-update.exe'), helper);
    const child = spawn(helper, [String(process.pid), program, next, previous, failure], {
      cwd: work, detached: true, windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'],
    });
    const started = await Promise.race([once(child.stdout, 'data'), once(child, 'exit')]);
    if (String(started[0]) !== 'R') throw Error('Installer did not start');
    child.stdout.destroy();
    child.unref();
    return;
  }
  // Both POSIX targets can exchange nonempty directories in a single
  // filesystem operation. The old tree remains in the staging directory.
  const helper = fileURLToPath(new URL('./exchange.py', import.meta.url));
  await run(python, ['-I', helper, program, next], { cwd: dirname(program) });
}

async function unpack(paths, work, archive, version, signal) {
  const mac = process.platform === 'darwin';
  const options = { signal, windowsHide: true };
  if (mac) {
    await run('/usr/bin/ditto', ['-x', '-k', archive, work], options);
  } else {
    const tar = process.platform === 'win32' ? join(process.env.SystemRoot, 'System32/tar.exe') : '/usr/bin/tar';
    await run(tar, ['-xf', archive, '-C', work], options);
  }
  const next = join(work, mac ? 'Miai Riichi Viewer.app' : 'Miai Riichi Viewer');
  if (mac) await run('/usr/bin/codesign', ['--verify', '--deep', '--strict', next], options);
  const resources = join(next, mac ? 'Contents/Resources' : 'resources');
  if (process.platform === 'win32' && !(await stat(join(resources, 'miai-update.exe'))).isFile()) {
    throw Error('Missing Windows updater');
  }
  const info = JSON.parse(await readFile(join(resources, 'app/package.json'), 'utf8'));
  if (info.version !== version) throw Error('Wrong packaged application version');
  for (const file of [join(next, relative(paths.program, paths.executable)),
    join(next, relative(paths.program, paths.python)), join(resources, 'app', info.main),
    join(resources, 'updates.pem')]) {
    if (!(await stat(file)).isFile()) throw Error('Incomplete application');
  }
  await rm(archive);
  return next;
}

export function stageRelease(paths, root) {
  return async (offer, signal, progress) => {
    const app = offer.kind === 'app';
    const live = app ? paths.program : join(paths.data, 'models');
    const work = await mkdtemp(join(dirname(live), '.miai-'));
    const previous = join(work, 'previous');
    try {
      const files = app ? [join(work, 'application')] : offer.files.map(file => {
        if (basename(file.name) !== file.name) throw Error('Invalid model filename');
        return join(work, file.name);
      });
      await downloadFiles(root, offer, files, signal, progress);
      let next;
      if (app) {
        next = await unpack(paths, work, files[0], offer.version, signal);
      } else {
        // The same installer as a first install checks encodings, player
        // counts and both hashes before publishing the pair.
        await run(paths.python, ['-m', 'miai.riichi.local.packages', '--data', work, '--source', work, '--version', offer.version,
          '--sha256-3p', offer.files[0].sha256, '--sha256-4p', offer.files[1].sha256],
        { cwd: checkout, windowsHide: true, signal });
        next = join(work, 'models');
        for (const file of files) await rm(file);
      }
      signal.throwIfAborted();
      return {
        async install() {
          if (app) return replaceProgram(paths, next, previous);
          await rename(live, previous);
          try {
            await rename(next, live);
          } catch (error) {
            await rename(previous, live);
            throw error;
          }
        },
      };
    } catch (error) {
      await rm(work, { force: true, recursive: true });
      throw error;
    }
  };
}
