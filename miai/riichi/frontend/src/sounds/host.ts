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
import type { SoundAction } from './trigger.js';
import type { WoodSound } from './voices.js';

/** Reads a Tenhou sound pack from its link or its file: its clips, and for each voice the clip of every move it covers. */
export type ReadTenhouSounds = (
  source: { kind: 'link'; value: string } | { kind: 'file'; value: string; name: string },
) => Promise<{ name: string; audio: { name: string; bytes: ArrayBuffer }[]; variants: Partial<Record<SoundAction, number>>[] }>;

/** What each host supplies for the table's sounds. */
export interface SoundHost {
  /** The addresses of the built-in sounds, each with its takes. */
  takes: Readonly<Record<WoodSound, readonly string[]>>;
  /** The volume until the player sets one. */
  level: number;
  read: ReadTenhouSounds;
}

/** A host's built-in files, named `<sound>-<take>`, by the sound each one is a take of. */
export function takesOf(files: Readonly<Record<string, string>>): SoundHost['takes'] {
  const takes: Partial<Record<string, string[]>> = {};
  for (const path of Object.keys(files).sort()) {
    const [, sound] = /([a-z]+)-\d+\.\w+$/.exec(path)!;
    (takes[sound] ??= []).push(files[path]);
  }
  return takes as Record<WoodSound, string[]>;
}
