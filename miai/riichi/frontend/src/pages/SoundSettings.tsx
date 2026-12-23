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
import { CloseButton, useStrings } from '@miai/ui';
import { strings } from '../i18n';
import { SettingsTable } from '../settingsTable';
import type { DesktopBridge } from '../desktop';
import { SoundImport } from './SoundImport';
import { BUILT_IN, WOOD } from '../sounds/packs';
import type { Library, Pack } from '../sounds/packs';
import { importPacks, onSoundsChanged, readSounds, removePack, selectPack, setComputerPack, storeLevel, storedLevel } from '../sounds/clips';
/** Choose one pack for yourself and a pool for computer seats. With only the built-in
 *  sounds the assignments are implicit. Import stays in the list's last row. */
export default function SoundSettings(props: { read: DesktopBridge['tenhouSounds'] }): JSX.Element {
  const t = useStrings(strings);
  const [level, setLevel] = React.useState<number>(() => storedLevel());
  const [sounds, setSounds] = React.useState<Library | null>(null);
  const [importing, setImporting] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [failure, setFailure] = React.useState<string | null>(null);
  const label = (p: Pack) => p.id === WOOD ? t.soundDefault
    : p.voice === 'single' ? p.name : p.name + ' · ' + (p.voice === 'male' ? t.soundMale : t.soundFemale);

  React.useEffect(() => {
    let generation = 0;
    const read = async () => {
      const current = ++generation;
      try {
        const next = await readSounds();
        if (generation === current) setSounds(next);
      } catch {
        if (generation === current) setFailure(t.soundReadFailed);
      }
    };
    const stop = onSoundsChanged(() => { void read(); });
    void read();
    return () => { generation++; stop(); };
  }, [t]);

  async function save(request: Promise<void>) {
    setFailure(null);
    setSaving(true);
    try {
      await request;
    } catch {
      setFailure(t.soundSaveFailed);
    } finally {
      setSaving(false);
    }
  }
  function choose(next: number): void {
    storeLevel(next);
    setLevel(next);
  }

  const busy = sounds === null || saving;
  const packs = sounds?.packs ?? [BUILT_IN];
  const several = packs.length > 1;
  return (
    <div className="field home-ruled settings-sounds" role="group" aria-label={t.sounds}>
      <h2 className="home-block-title">{t.sounds}</h2>
      {importing && <SoundImport read={props.read} save={importPacks} close={() => setImporting(false)} />}
      <label className="settings-row settings-volume">
        <span>{t.soundVolume}</span>
        <input type="range" min={0} max={100} step={1} value={level}
          onChange={event => choose(event.target.valueAsNumber)} />
        <output className="settings-value">{level}</output>
      </label>
      <SettingsTable rows={Math.min(5, packs.length + 1)} error={failure} widths={[null, '128px', '40px']} head={null}>
        {packs.map(p => {
          const name = label(p);
          const mine = sounds?.selected === p.id;
          const bots = sounds?.computers.includes(p.id) ?? false;
          return (
            <tr key={p.id}>
              <td title={name}>{name}</td>
              <td>
                {several && (
                  <div className="choices settings-sound-roles" role="group" aria-label={name}>
                    <button type="button" aria-pressed={mine} disabled={busy} onClick={() => { if (!mine) void save(selectPack(p.id)); }}>{t.soundMine}</button>
                    <button type="button" aria-pressed={bots} disabled={busy} onClick={() => void save(setComputerPack(p.id, !bots))}>{t.soundBots}</button>
                  </div>
                )}
              </td>
              <td>
                {p.id !== WOOD && <CloseButton label={`${t.soundRemove} · ${name}`} onClick={() => { if (!busy) void save(removePack(p.id)); }} />}
              </td>
            </tr>
          );
        })}
        <tr>
          <td colSpan={3} className="settings-table-action">
            <button type="button" disabled={busy} onClick={() => { setFailure(null); setImporting(true); }}>{t.soundImport}</button>
          </td>
        </tr>
      </SettingsTable>
    </div>
  );
}
