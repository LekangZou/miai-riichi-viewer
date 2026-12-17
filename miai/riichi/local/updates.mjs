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
// Only the main process sees the feed, signing key and staged files. A renderer can
// confirm the offered item, never supply a download address or a local path.
import { createHash, verify } from 'node:crypto';
import { createWriteStream, existsSync, readFileSync, unlinkSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pipeline } from 'node:stream/promises';

export function buildNumber(version) {
  const match = /^(\d+)\.(\d+)\.build(\d{6})$/.exec(version);
  if (!match) throw Error('Invalid desktop release version');
  return match.slice(1).map(Number);
}

function newer(candidate, installed) {
  const current = buildNumber(installed);
  const result = buildNumber(candidate).map((part, index) => part - current[index]);
  return (result.find(difference => difference !== 0) ?? 0) > 0;
}

async function get(url, signal) {
  const response = await fetch(url, { signal, redirect: 'error', credentials: 'omit' });
  if (!response.ok) throw Error('Update request failed (' + response.status + ')');
  return response;
}

export function signedFeed({ base, target, publicKey, version, data }) {
  const root = new URL(target + '/', base);
  return async signal => {
    const { payload, signature } = await (await get(new URL('latest.json', root), signal)).json();
    if (!verify(null, Buffer.from(payload), publicKey, Buffer.from(signature, 'base64'))) {
      throw Error('Invalid update signature');
    }
    const release = JSON.parse(payload);
    if (release.target !== target) throw Error('Update for a different platform');
    if (newer(release.app.version, version)) {
      return { kind: 'app', version: release.app.version, files: [release.app.archive] };
    }
    // A model pair is published for exactly one application build. Old feeds
    // cannot send a newer installation back to a previous application.
    if (release.app.version !== version || release.models === null) return null;
    const installed = JSON.parse(await readFile(join(data, 'models', 'sha256.json'), 'utf8'));
    const { version: name, pair } = release.models;
    const current = await readFile(join(data, 'models', 'release.txt'), 'utf8');
    if (name < current) return null;
    if (pair[3].sha256 === installed[3] && pair[4].sha256 === installed[4]) return null;
    return { kind: 'models', version: name, files: [pair[3], pair[4]] };
  };
}

export async function downloadFiles(root, offer, paths, signal, progress) {
  const size = offer.files.reduce((sum, file) => sum + file.bytes, 0);
  let bytes = 0;
  for (const [index, file] of offer.files.entries()) {
    if (!/^[a-f0-9]{64}$/.test(file.sha256) || !Number.isSafeInteger(file.bytes) || file.bytes <= 0) {
      throw Error('Invalid update file');
    }
    const response = await get(new URL(file.sha256, root), signal);
    const hash = createHash('sha256');
    let received = 0;
    await pipeline(response.body, async function* (source) {
      for await (const chunk of source) {
        received += chunk.length;
        if (received > file.bytes) throw Error('Unexpected update size');
        hash.update(chunk);
        bytes += chunk.length;
        progress(Math.floor(100 * bytes / size));
        yield chunk;
      }
    }, createWriteStream(paths[index], { flags: 'wx' }), { signal });
    if (received !== file.bytes || hash.digest('hex') !== file.sha256) throw Error('Update content mismatch');
  }
}

/** One owner for all windows. Only an opted-in launch schedules an automatic check. */
export function createUpdates({ preference, write, feed, stage, notify, failure }) {
  const automatic = feed !== null && existsSync(preference) && readFileSync(preference, 'utf8') === 'true';
  const empty = { kind: 'app', version: '', percent: 0 };
  let state = { ...empty, automatic, status: feed === null ? 'unavailable' : 'idle' };
  if (feed && existsSync(failure)) {
    console.error('Last desktop installation failed', readFileSync(failure, 'utf8'));
    state.status = 'failed';
    unlinkSync(failure);
  }
  let offer;
  let pending;
  let running;
  let closed = false;
  function publish(changes) {
    state = { ...state, ...changes };
    notify(state);
    return state;
  }
  async function prepare(signal) {
    publish({ status: 'downloading', percent: 0 });
    pending = await stage(offer, signal, percent => {
      if (state.percent !== percent) publish({ percent });
    });
    publish({ status: 'ready', percent: 100 });
  }
  function run(background, work) {
    if (closed || !feed || pending || running) return Promise.resolve(state);
    const request = new AbortController();
    const active = { request, background };
    running = active;
    const done = (async () => {
      try {
        await work(request.signal);
      } catch (error) {
        if (!request.signal.aborted) console.error('Desktop update failed', error);
        publish({ ...empty, status: request.signal.aborted ? 'idle' : 'failed' });
      } finally {
        running = null;
      }
      return state;
    })();
    active.done = done;
    return done;
  }
  function check(background) {
    return run(background, async signal => {
      publish({ ...empty, status: 'checking' });
      offer = await feed(signal);
      signal.throwIfAborted();
      if (!offer) return publish({ status: 'current' });
      publish({ status: 'available', kind: offer.kind, version: offer.version });
      if (background && state.automatic && offer.kind === 'app') await prepare(signal);
    });
  }
  return {
    read: () => state,
    start: () => state.automatic && state.status === 'idle' ? check(true) : Promise.resolve(state),
    check: () => check(false),
    download(kind) {
      if (state.status !== 'available' || kind !== offer.kind) return Promise.resolve(state);
      return run(false, prepare);
    },
    automatic(enabled) {
      if (closed || !feed || typeof enabled !== 'boolean') return state;
      write(preference, enabled);
      if (!enabled && running?.background) running.request.abort();
      return publish({ automatic: enabled });
    },
    async finish() {
      closed = true;
      if (running) {
        running.request.abort();
        await running.done;
      }
      if (!pending) return;
      try {
        await pending.install();
      } catch (error) {
        // The last window has closed. Surface this failure in Settings on
        // the next launch, just like the Windows helper does after exit.
        write(failure, String(error));
        throw error;
      }
    },
  };
}
