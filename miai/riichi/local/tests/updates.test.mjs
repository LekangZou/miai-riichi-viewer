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
import assert from 'node:assert/strict';
import { createHash, createPrivateKey, createPublicKey, sign } from 'node:crypto';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { createUpdates, downloadArchive, signedFeed } from '../updates.mjs';

const releases = 'https://github.com/nanomena/miai-riichi-viewer/releases';
const privateKey = createPrivateKey({
  format: 'der', type: 'pkcs8',
  key: Buffer.concat([Buffer.from('302e020100300506032b657004220420', 'hex'), Buffer.alloc(32)]),
});
const publicKey = createPublicKey(privateKey);
const version = '0.91.build261217';

const original = { version: '2612', sha256: { 3: 'a'.repeat(64), 4: 'b'.repeat(64) } };

async function installation(t) {
  const folder = await mkdtemp(join(tmpdir(), 'viewer-update-'));
  t.after(() => rm(folder, { recursive: true, force: true }));
  await writeFile(join(folder, 'release.txt'), original.version);
  await writeFile(join(folder, 'sha256.json'), JSON.stringify(original.sha256));
  return folder;
}

function signed(models) {
  const archives = {};
  for (const target of ['win32-x64', 'linux-x64']) {
    archives[target] = { models, bytes: target.length, sha256: createHash('sha256').update(target).digest('hex') };
  }
  const payload = JSON.stringify({ version, archives });
  return { payload, signature: sign(null, Buffer.from(payload), privateKey).toString('base64') };
}

for (const [target, suffix] of [['win32-x64', 'win-x64.zip'], ['linux-x64', 'linux-x64.tar.gz']]) {
  test(target + ' checks Latest and downloads the signed tag after confirmation', async t => {
    const folder = await installation(t);
    const asset = join(folder, 'archive');
    const urls = [];
    t.mock.method(globalThis, 'fetch', async (url, options) => {
      assert.equal(options.redirect, 'follow');
      assert.equal(options.credentials, 'omit');
      urls.push(url);
      return urls.length === 1 ? Response.json(signed(original)) : new Response(target);
    });
    let installed = false;
    const states = [];
    const updates = createUpdates({
      preference: join(folder, 'preference'), failure: join(folder, 'failure'),
      feed: signedFeed({ target, models: folder, version: '0.90.build261217', publicKey }),
      stage: async (offer, signal, progress) => {
        await downloadArchive(offer, asset, signal, progress);
        return { install() { installed = true; } };
      },
      notify: state => states.push(state.status),
    });
    assert.equal((await updates.start()).status, 'idle');
    assert.equal(urls.length, 0);
    assert.equal((await updates.check()).status, 'available');
    assert.deepEqual(urls, [releases + '/latest/download/updates.json']);
    assert.equal((await updates.download('app')).status, 'ready');
    assert.equal(urls[1], releases + '/download/' + version + '/Miai-Riichi-Viewer-' + version + '-' + suffix);
    assert.equal(await readFile(asset, 'utf8'), target);
    assert.ok(states.includes('downloading'));
    assert.equal(installed, false);
    await updates.finish();
    assert.equal(installed, true);
  });
}

test('current and newer installations do not downgrade and tampering fails verification', async t => {
  const models = await installation(t);
  const manifest = signed(original);
  t.mock.method(globalThis, 'fetch', async () => Response.json(manifest));
  const feed = installed => signedFeed({ target: 'linux-x64', publicKey, models, version: installed });
  const signal = new AbortController().signal;
  assert.equal(await feed(version)(signal), null);
  assert.equal(await feed('0.92.build261217')(signal), null);
  manifest.payload = manifest.payload.replace('0.91', '0.93');
  await assert.rejects(feed(version)(signal), /signature/);
});

test('a changed or truncated download cannot be installed', async t => {
  const folder = await mkdtemp(join(tmpdir(), 'viewer-update-'));
  t.after(() => rm(folder, { recursive: true, force: true }));
  const signal = new AbortController().signal;
  const offer = { url: releases, archive: { bytes: 3, sha256: createHash('sha256').update('app').digest('hex') } };
  let content;
  t.mock.method(globalThis, 'fetch', async () => new Response(content));
  for (content of ['bad', 'ap', 'extra']) {
    await assert.rejects(downloadArchive(offer, join(folder, content), signal, () => {}), /size|mismatch/);
  }
});


for (const [name, bundle, confirm] of [
  ['unchanged models', original, false],
  ['new release', { ...original, version: '2612b' }, false],
  ['changed weights under the same release', { ...original, sha256: { ...original.sha256, 4: 'c'.repeat(64) } }, true],
]) {
  test('automatic app updates with ' + name, async t => {
    const folder = await installation(t);
    const preference = join(folder, 'preference');
    await writeFile(preference, 'true');
    const manifest = signed(bundle);
    t.mock.method(globalThis, 'fetch', async () => Response.json(manifest));
    const staged = [], installed = [];
    const updates = createUpdates({
      preference, failure: join(folder, 'failure'),
      feed: signedFeed({ target: 'linux-x64', models: folder, publicKey, version: '0.90.build261217' }),
      stage: async offer => {
        staged.push(offer.kind);
        return { install() { installed.push(offer.kind); } };
      },
      notify: t.mock.fn(),
    });
    const state = await updates.start();
    assert.equal(state.version, version);
    assert.equal(state.modelVersion, bundle.version);
    if (bundle === original) {
      assert.equal(state.status, 'ready');
      assert.deepEqual(staged, ['app']);
    } else {
      assert.equal(state.kind, 'models');
      assert.equal(state.status, 'available');
      assert.equal((await updates.download('app')).status, 'available');
      assert.deepEqual(staged, []);
      if (confirm) assert.equal((await updates.download('models')).status, 'ready');
    }
    assert.deepEqual(installed, []);
    await updates.finish();
    assert.deepEqual(installed, bundle === original ? ['app'] : confirm ? ['models'] : []);
  });
}
