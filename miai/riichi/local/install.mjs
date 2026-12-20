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
import { isDeepStrictEqual, promisify } from 'node:util';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { copyFile, mkdtemp, readFile, rm, stat } from 'node:fs/promises';
import { dirname, join, relative, resolve } from 'node:path';
import { downloadArchive, installedModels } from './updates.mjs';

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

async function unpack(paths, work, archive, offer, signal) {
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
  if (info.version !== offer.version) throw Error('Wrong packaged application version');
  if (!isDeepStrictEqual(installedModels(join(resources, 'app/models')), offer.archive.models)) {
    throw Error('Wrong packaged models');
  }
  for (const file of [join(next, relative(paths.program, paths.executable)),
    join(next, relative(paths.program, paths.python)), join(resources, 'app', info.main),
    join(resources, 'updates.pem')]) {
    if (!(await stat(file)).isFile()) throw Error('Incomplete application');
  }
  await rm(archive);
  return next;
}

export function stageRelease(paths) {
  return async (offer, signal, progress) => {
    const work = await mkdtemp(join(dirname(paths.program), '.miai-'));
    try {
      const archive = join(work, 'application');
      await downloadArchive(offer, archive, signal, progress);
      const next = await unpack(paths, work, archive, offer, signal);
      signal.throwIfAborted();
      return { install: () => replaceProgram(paths, next, join(work, 'previous')) };
    } catch (error) {
      await rm(work, { force: true, recursive: true });
      throw error;
    }
  };
}
