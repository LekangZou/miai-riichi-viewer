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
// Tenhou's Web/app SE file index: https://tenhou.net/3/se_setting_sample.html
// Download only the clips named by the sound manifest, in the main process (which has no browser cookies) or in a page.
// Dedicated voices precede the shared NAKI and AGARI effects.
const calls = { pon: [25, 8], kan: [27, 8], chi: [29, 8], riichi: [31], ron: [33, 10], tsumo: [35, 10] };

async function download(url) {
  if (!['https:', 'http:'].includes(url.protocol)) throw new Error('Expected a web link');
  const response = await fetch(url);
  if (!response.ok) throw new Error('Sound download failed');
  return response;
}

export async function tenhouSounds(source) {
  const response = source.kind === 'link' ? await download(new URL(source.value)) : null;
  const { ver, se } = response ? await response.json() : JSON.parse(source.value);
  if (ver !== 1) throw new Error('Expected a Tenhou SE file');
  const base = response?.url;
  const label = response ? new URL(base).pathname.split('/').pop() : source.name;
  const clips = new Map();
  function clip(index) {
    const link = se[index].url;
    if (!link) throw new Error('Missing clip URL');
    const url = new URL(link, base);
    if (!clips.has(url.href)) {
      const id = clips.size;
      clips.set(url.href, { id, name: url.pathname.split('/').pop(), url });
    }
    return clips.get(url.href).id;
  }
  // A single voice can cover some calls while only the other voice covers the rest.
  const variants = [0, 1].map(side => {
    const actions = {};
    if (6 in se) actions.discard = clip(6);
    if (9 in se) actions.kita = clip(9);
    for (const [action, [first, ...shared]] of Object.entries(calls)) {
      const index = [first + side, first + 1 - side, ...shared].find(i => i in se);
      if (index !== undefined) actions[action] = clip(index);
    }
    if ('kan' in actions) actions.added = actions.kan;
    return actions;
  });
  if (!clips.size) throw new Error('No matching table sounds');
  const audio = await Promise.all([...clips.values()].map(async ({ name, url }) => ({
    name, bytes: await (await download(url)).arrayBuffer(),
  })));
  const both = Object.values(calls).some(([first]) => first in se && first + 1 in se);
  return { name: label || new URL(base).hostname, audio, variants: both ? variants : [variants[0]] };
}
