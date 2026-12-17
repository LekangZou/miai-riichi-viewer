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
import React from 'react';
import type { LiveView } from '../board/live';
import type { TableState } from '../board/replay';
import { onSoundsChanged, readSounds, tablePacks } from './clips';
import { SoundPlayer } from './player';
import { hear, soundDue } from './trigger';
import type { Heard } from './trigger';

export interface TableSoundsProps {
  code: string;
  view: LiveView;
  /** Which opening of the socket this is. */
  connection: number;
  steps: readonly TableState[];
  /** The step on the table, -1 before the first. */
  at: number;
}

/** The desktop table's sounds: each move as the table shows it, only for moves that came while this page listened. */
export default function TableSounds(props: TableSoundsProps): null {
  const [player] = React.useState(() => new SoundPlayer());
  const ready = React.useRef<Promise<void> | null>(null);
  const { code, view } = props;
  const [bots] = React.useState(view.miai_seats);
  React.useEffect(() => {
    let active = true;
    async function load() {
      const sounds = await readSounds();
      const seats = await tablePacks(code, bots, sounds);
      if (active) await player.load(sounds, seats);
    }
    const update = () => {
      ready.current = load();
      void ready.current.catch(error => console.error('Loading table sounds failed', error));
    };
    update();
    const stop = onSoundsChanged(update);
    return () => {
      active = false;
      stop();
      ready.current = null;
      player.close();
    };
  }, [player, code, bots]);
  const heard = React.useRef<Heard | null>(null);
  React.useEffect(() => {
    heard.current = hear(heard.current, props.connection, props.view);
  }, [props.connection, props.view]);
  const before = React.useRef<number | null>(null);
  React.useEffect(() => {
    const due = soundDue(props.steps, before.current, props.at, heard.current?.baseline ?? null);
    before.current = props.at;
    if (due === null) return;
    let current = true;
    void ready.current?.then(() => {
      if (current) player.play(due, props.steps[props.at].actor);
    }, () => { /* The load already reported the failure. */ });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- Sounds when the step on the table changes, reading that render's steps.
  }, [props.at]);
  return null;
}
