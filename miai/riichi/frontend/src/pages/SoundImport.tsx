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
import { ErrorBubble, useStrings } from '@miai/ui';
import { strings } from '../i18n';
import type { SoundHost } from '../sounds/host';
import type { Pack } from '../sounds/packs';

type Import = SoundHost['read'];

/** Download and decode everything before offering a voice or writing anything to the profile. */
export function SoundImport(props: {
  read: Import;
  save: (packs: Pack[], selected: string) => Promise<void>;
  close: () => void;
}) {
  const t = useStrings(strings);
  const dialog = React.useRef<HTMLDialogElement>(null);
  const file = React.useRef<HTMLInputElement>(null);
  const [link, setLink] = React.useState('');
  const [name, setName] = React.useState('');
  const [packs, setPacks] = React.useState<Pack[]>([]);
  const [choice, setChoice] = React.useState(0);
  const [busy, setBusy] = React.useState(false);
  const [message, setMessage] = React.useState('');
  React.useLayoutEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => modal.close();
  }, []);

  async function read(local: File | null) {
    setBusy(true);
    setMessage('');
    try {
      const source: Parameters<Import>[0] = local
        ? { kind: 'file', value: await local.text(), name: local.name }
        : { kind: 'link', value: link.trim() };
      const { name, audio, variants } = await props.read(source);
      if (!dialog.current) return;
      const files = audio.map(part => ({ name: part.name, data: new Blob([part.bytes]) }));
      const context = new OfflineAudioContext(1, 1, 48000);
      await Promise.all(audio.map(part => context.decodeAudioData(part.bytes)));
      if (!dialog.current) return;
      setName(name.replace(/\.json$/i, ''));
      setPacks(variants.map((actions, i) => ({
        id: crypto.randomUUID(), name, voice: variants.length === 1 ? 'single' : i === 0 ? 'male' : 'female',
        files: Object.fromEntries(Object.entries(actions).map(([action, id]) => [action, files[id]])),
      })));
    } catch {
      setMessage(t.soundImportFailed);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setBusy(true);
    try {
      await props.save(packs.map(pack => ({ ...pack, name })), packs[choice].id);
      props.close();
    } catch {
      setMessage(t.soundSaveFailed);
      setBusy(false);
    }
  }

  const ready = packs.length !== 0;
  return (
    <dialog className="viewer-import sound-import" ref={dialog} aria-label={t.soundImport} onCancel={props.close}>
      <form className="card-panel" onSubmit={e => { e.preventDefault(); void (ready ? save() : read(null)); }}>
        {ready ? <>
          <label className="field">
            <span>{t.soundPack}</span>
            <input autoFocus value={name} disabled={busy} onChange={e => setName(e.target.value)} />
          </label>
          {packs.length === 2 && <div className="field"><span>{t.soundMyVoice}</span>
            <div className="choices" role="group" aria-label={t.soundMyVoice}>
              {[t.soundMale, t.soundFemale].map((label, i) =>
                <button type="button" key={label} disabled={busy} aria-pressed={choice === i} onClick={() => setChoice(i)}>{label}</button>)}
            </div>
          </div>}
        </> : <label className="field">
          <span>{t.soundLink}</span>
          <input type="url" autoFocus spellCheck={false} placeholder="https://…/sample.json"
            value={link} disabled={busy} onChange={e => setLink(e.target.value)} />
        </label>}
        <input ref={file} type="file" accept=".json,application/json" hidden onChange={e => {
          const chosen = e.target.files?.[0];
          e.target.value = '';
          if (chosen) void read(chosen);
        }} />
        <div className="settings-actions">
          <button type="button" className="secondary-button" disabled={ready && busy} onClick={props.close}>{t.cancel}</button>
          {!ready && <button type="button" className="secondary-button" disabled={busy}
            onClick={() => file.current?.click()}>{t.soundOpenFile}</button>}
          <button type="submit" className="primary-button" disabled={busy || (!ready && !link.trim())}>
            {ready ? t.soundApply : busy ? t.readingLink : t.readLink}
          </button>
        </div>
      </form>
      {message && <ErrorBubble text={message} />}
    </dialog>
  );
}
