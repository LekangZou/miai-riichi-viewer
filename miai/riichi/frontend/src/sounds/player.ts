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
import { readAsset } from '@miai/ui';
import { soundGain } from './levels.js';
import { storedLevel } from './clips.js';
import { SOUND_ACTIONS, type SoundAction } from './trigger.js';
import { WOOD_SOUNDS, VOICES } from './voices.js';
import type { Library } from './packs.js';
import type { WoodSound } from './voices.js';

// Vite gives each rendered take a content-hashed URL, including across local upgrades.
const files = import.meta.glob<string>('/generated-sounds/*.wav', { eager: true, query: '?url', import: 'default' });

/** Plays the table's sounds through one audio context: the player's own sound for a move where there is one, else
 *  the default, at the profile's level. */
export class SoundPlayer {
  private context: AudioContext | null = null;
  private wood = new Map<WoodSound, AudioBuffer[]>();
  private takes = new Map<WoodSound, number>();
  private clips = new Map<string, Map<SoundAction, AudioBuffer>>();
  private selected = '';
  private seats: Record<number, string> = {};
  private loads = 0;

  private audio(): AudioContext {
    this.context ??= new AudioContext();
    if (this.context.state === 'suspended') void this.context.resume();
    return this.context;
  }

  /** Decode the short built-in takes once per window, then only the packs used here. */
  async load(sounds: Library, seats: Record<number, string>): Promise<void> {
    const load = ++this.loads;
    const context = this.audio();
    const clips = new Map<string, Map<SoundAction, AudioBuffer>>();
    const decoded = new Map<Blob, Promise<AudioBuffer>>();
    const ids = new Set([sounds.selected, ...Object.values(seats)]);
    await Promise.all(sounds.packs.filter(pack => ids.has(pack.id)).map(async pack => {
      const buffers = new Map<SoundAction, AudioBuffer>();
      clips.set(pack.id, buffers);
      for (const action of SOUND_ACTIONS) {
        const file = pack.files[action];
        if (!file) continue;
        const data = decoded.get(file.data) ?? file.data.arrayBuffer().then(bytes => context.decodeAudioData(bytes));
        decoded.set(file.data, data);
        buffers.set(action, await data);
      }
    }));
    if (!this.wood.size) {
      const wood = new Map<WoodSound, AudioBuffer[]>();
      await Promise.all(WOOD_SOUNDS.map(async sound => {
        const takes = await Promise.all([0, 1, 2, 3].map(async take => {
          const bytes = await readAsset(files[`/generated-sounds/${sound}-${take}.wav`]);
          return context.decodeAudioData(bytes);
        }));
        wood.set(sound, takes);
      }));
      if (load === this.loads) this.wood = wood;
    }
    if (load !== this.loads) return;
    this.clips = clips;
    this.selected = sounds.selected;
    this.seats = seats;
  }

  play(action: SoundAction, seat: number | null): void {
    const gain = soundGain(storedLevel());
    if (gain === 0) return;
    const context = this.audio();
    const out = context.createGain();
    out.gain.value = gain;
    out.connect(context.destination);
    const pack = seat === null ? this.selected : this.seats[seat] ?? this.selected;
    let clip = this.clips.get(pack)?.get(action);
    if (!clip) {
      const voice = VOICES[action];
      const takes = this.wood.get(voice)!;
      const index = this.takes.get(voice) ?? 0;
      clip = takes[index];
      this.takes.set(voice, (index + 1) % takes.length);
    }
    const source = context.createBufferSource();
    source.buffer = clip;
    source.connect(out);
    source.onended = () => out.disconnect();
    source.start();
  }

  close(): void {
    this.loads++;
    void this.context?.close();
    this.context = null;
  }
}
