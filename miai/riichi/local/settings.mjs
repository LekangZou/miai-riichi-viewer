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
// What the settings page reads from the app and the actions it asks for, answered over IPC in the main process.
// The page reaches these only through the calls in preload.cjs.
import { app, BrowserWindow, ipcMain, session, shell } from 'electron';
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { isIP } from 'node:net';
import { promisify } from 'node:util';
import { checkout } from './viewer.mjs';
import { tenhouSounds } from './tenhou.mjs';
import { stageRelease } from './install.mjs';
import { createUpdates, signedFeed } from './updates.mjs';
import { existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { lstat, readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

export function viewerPreferences() {
  return {
    contextIsolation: true, sandbox: true, nodeIntegration: false,
    preload: fileURLToPath(new URL('./preload.cjs', import.meta.url)),
    additionalArguments: ['--viewer-languages=' + JSON.stringify(app.getPreferredSystemLanguages())],
  };
}

/** The data root's parts the page shows, by the names main.mjs and packages.py give them. */
const PARTS = { models: 'models', library: 'library', profile: 'profile', logs: 'logs' };

/** Bytes under `path` but outside `skip`, symbolic links counted as themselves. A part the app has not made yet holds
 *  nothing. */
async function sizeOf(path, skip) {
  if (path === skip) return 0;
  let stat;
  try {
    stat = await lstat(path);
  } catch (error) {
    if (error.code === 'ENOENT') return 0;
    throw error;
  }
  if (!stat.isDirectory()) return stat.size;
  const sizes = await Promise.all((await readdir(path)).map(name => sizeOf(join(path, name), skip)));
  return sizes.reduce((a, b) => a + b, 0);
}

function slot({ protocol, host, port, model }) {
  if (protocol === 'integrated') return { protocol };
  if (protocol === 'mikiri') return { protocol, model };
  if (!isIP(host) || protocol !== 'miai' || !Number.isInteger(port) || port < 1 || port > 65535 ||
      typeof model !== 'string' || !model) {
    throw new Error('Invalid local bot settings.');
  }
  return { protocol, host, port, model };
}

function readModels(data) {
  const raw = readFileSync(join(data, 'comparisons.json'), 'utf8');
  return { comparisons: JSON.parse(raw), comparisonRevision: createHash('sha256').update(raw).digest('hex') };
}

function writeSettings(target, value) {
  const pending = target + '.tmp';
  // Save an entire list before publishing it to the local analysis process.
  const raw = JSON.stringify(value);
  writeFileSync(pending, raw);
  renameSync(pending, target);
  return raw;
}

async function readSettings(data, cache) {
  // The session's HTTP cache lives in its storage directory, inside profile/: shown on its own line, not in the profile's.
  const http = join(cache.storagePath, 'Cache');
  // A busy directory or cache only affects its own size, never the catalog or version.
  const parts = [...Object.keys(PARTS), 'cache'];
  const sizes = await Promise.allSettled([
    ...Object.values(PARTS).map(part => sizeOf(join(data, part), http)), cache.getCacheSize(),
  ]);
  const usage = Object.fromEntries(sizes.map((result, index) => {
    const part = parts[index];
    if (result.status === 'fulfilled') return [part, result.value];
    console.error('Cannot measure ' + part, result.reason);
    return [part, 'unavailable'];
  }));
  return { ...readModels(data), version: app.getVersion(), usage };
}

/** Answers the settings page for the data root `data`. */
export function serveSettings(data, python, program) {
  // The renderer selects only files already published by GameLogs, never a path.
  const games = join(data, 'library', 'games');
  const files = new Map();
  ipcMain.handle('library:list', async () => {
    const present = [];
    const arrived = [];
    for (const file of await readdir(games, { withFileTypes: true })) {
      if (!file.isFile() || !/^[0-9a-f]{20}\.json$/.test(file.name)) continue;
      const id = file.name.slice(0, -5);
      present.push(id);
      if (!files.has(id)) arrived.push({ id, path: join(games, file.name) });
    }
    if (arrived.length) {
      // Logs never change: each is read once, by the reader the review uses, for what the list shows of it.
      const result = promisify(execFile)(python, ['-m', 'miai.riichi.local.library'], {
        cwd: checkout, windowsHide: true, maxBuffer: Infinity,
        env: { ...process.env, PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' },
      });
      result.child.stdin.end(JSON.stringify(arrived.map(game => game.path)));
      const read = JSON.parse((await result).stdout);
      for (const [at, { id, path }] of arrived.entries()) {
        files.set(id, { path, entry: read[at] && { id, savedAt: (await lstat(path)).mtimeMs, ...read[at] } });
      }
    }
    // Newest first; a log the review cannot read is left out.
    return present.map(id => files.get(id).entry).filter(Boolean).sort((a, b) => b.savedAt - a.savedAt);
  });
  ipcMain.handle('library:log', async (_, id) => {
    const file = files.get(id);
    if (!file) throw new Error('Unknown game');
    return JSON.parse(await readFile(file.path, 'utf8'));
  });
  const probes = new Map();
  const key = (sender, players) => sender.id + '/' + players;
  ipcMain.on('settings:cancel-probe', ({ sender }, players) => probes.get(key(sender, players))?.abort());
  ipcMain.handle('settings:probe', async ({ sender }, players, address) => {
    const id = key(sender, players);
    probes.get(id)?.abort();
    const control = new AbortController();
    probes.set(id, control);
    const stop = () => control.abort();
    sender.once('destroyed', stop);
    app.once('before-quit', stop);
    try {
      const result = promisify(execFile)(python, ['-m', 'miai.riichi.local.bot_connection'], {
        cwd: checkout, windowsHide: true, signal: control.signal,
        env: { ...process.env, PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' },
      });
      result.child.stdin.on('error', stop);
      result.child.stdin.end(JSON.stringify({ players, address }));
      const { stdout } = await result;
      return JSON.parse(stdout);
    } catch {
      return null;
    } finally {
      sender.off('destroyed', stop);
      app.off('before-quit', stop);
      if (probes.get(id) === control) probes.delete(id);
    }
  });
  const cache = session.defaultSession;
  ipcMain.handle('settings:tenhou-sounds', (_, source) => tenhouSounds(source));
  ipcMain.handle('settings:models', () => readModels(data));
  ipcMain.handle('settings:read', () => readSettings(data, cache));
  ipcMain.handle('settings:save-comparisons', (_, players, items) => {
    const { comparisons } = readModels(data);
    comparisons[players] = items.map(({ label, roles, slot: source, mode }) =>
      ({ label, roles, slot: slot(source), mode }));
    writeSettings(join(data, 'comparisons.json'), comparisons);
  });
  ipcMain.handle('settings:open-data', () => shell.openPath(data));
  ipcMain.handle('settings:clear-cache', async () => {
    await cache.clearCache();
    return cache.getCacheSize();
  });

  const updateKey = join(process.resourcesPath, 'updates.pem');
  const target = process.platform + '-' + process.arch;
  const base = new URL('https://download.miai.moe/riichi/');
  const failure = join(data, 'update-failed.txt');
  const updates = createUpdates({
    preference: join(data, 'auto-update.json'), write: writeSettings, failure,
    feed: app.isPackaged && existsSync(updateKey) ? signedFeed({
      base, target, publicKey: readFileSync(updateKey), version: app.getVersion(), data,
    }) : null,
    stage: stageRelease({ program, data, python, executable: process.execPath, failure }, new URL(target + '/', base)),
    notify(state) {
      for (const win of BrowserWindow.getAllWindows()) {
        if (!win.webContents.isDestroyed()) win.webContents.send('updates:changed', state);
      }
    },
  });
  ipcMain.handle('updates:state', () => updates.read());
  ipcMain.handle('updates:automatic', (_, enabled) => updates.automatic(enabled));
  ipcMain.handle('updates:check', () => updates.check());
  ipcMain.handle('updates:download', (_, kind) => updates.download(kind));
  return updates;
}
