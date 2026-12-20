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
// Sign the exact archives that ship with this tag. Read the private key from stdin.
import { execFileSync } from 'node:child_process';
import { createHash, sign, verify } from 'node:crypto';
import { createReadStream, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { archiveName, modelSet } from '../miai/riichi/local/updates.mjs';

const [version, directory] = process.argv.slice(2);
const archives = {};
for (const target of ['linux-x64', 'win32-x64']) {
  const file = join(directory, archiveName(version, target));
  const hash = createHash('sha256');
  let bytes = 0;
  for await (const chunk of createReadStream(file)) {
    hash.update(chunk);
    bytes += chunk.length;
  }
  const models = modelSet(name => {
    const member = 'Miai Riichi Viewer/resources/app/models/' + name;
    const [command, flag] = target === 'linux-x64' ? ['tar', '-xOzf'] : ['unzip', '-p'];
    return execFileSync(command, [flag, file, member], { encoding: 'utf8' });
  });
  archives[target] = { bytes, sha256: hash.digest('hex'), models };
}
const payload = JSON.stringify({ version, archives });
const signature = sign(null, Buffer.from(payload), readFileSync(0));
const publicKey = readFileSync(new URL('./updates.pem', import.meta.url));
if (!verify(null, Buffer.from(payload), publicKey, signature)) throw Error('Wrong update key');
writeFileSync(join(directory, 'updates.json'), JSON.stringify({ payload, signature: signature.toString('base64') }) + '\n');
