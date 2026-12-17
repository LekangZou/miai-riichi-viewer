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
import { parseTiles } from './ops';

interface Keys {
  choosing: boolean;
  escape: () => void;
  undo: () => void;
  redo: () => void;
  step: (by: number) => void;
  enter: (() => void) | null;
  del: () => void;
  pickAll: (tiles: string[], drawnCut: boolean) => void;
}

/** Route shortcuts to the editor controls and send typed or pasted tiles through the same pick operation. */
export function useEditorKeys(editing: boolean, { choosing, escape, undo, redo, step, enter, del, pickAll }: Keys) {
  const typed = React.useRef('');
  const onKeyDown = (e: KeyboardEvent) => {
    const into = e.target as HTMLElement | null;
    if (into !== null && (into.tagName === 'INPUT' || into.tagName === 'TEXTAREA' || into.closest?.('select, .viewer-tools, dialog'))) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      typed.current = '';
      // Out of the shortcuts' tip or a button first, then out of the ways being chosen, then the frame home.
      if (document.activeElement instanceof HTMLElement && document.activeElement !== document.body) document.activeElement.blur();
      escape();
      return;
    }
    if (choosing) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); if (e.shiftKey) redo(); else undo(); return; }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); step(e.key === 'ArrowRight' ? 1 : -1); return; }
    if (e.key === 'Enter') {
      if (into?.closest?.('button')) return;
      if (enter) { e.preventDefault(); enter(); }
      return;
    }
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); del(); return; }
    if (/^[0-9]$/.test(e.key)) { typed.current += e.key; return; }
    if (/^[mpsz]$/i.test(e.key) && typed.current !== '') {
      const tiles = parseTiles(typed.current + e.key);
      typed.current = '';
      pickAll(tiles, false);
    }
  };
  const keys = React.useRef(onKeyDown);
  keys.current = onKeyDown;
  const pasted = React.useRef(pickAll);
  pasted.current = pickAll;
  React.useEffect(() => {
    if (!editing) return;
    const onKey = (e: KeyboardEvent) => keys.current(e);
    const onPaste = (e: ClipboardEvent) => {
      const into = e.target as HTMLElement | null;
      if (into !== null && (into.tagName === 'INPUT' || into.tagName === 'TEXTAREA' || into.closest?.('select, .viewer-tools, dialog'))) return;
      const tiles = parseTiles(e.clipboardData?.getData('text') ?? '');
      if (tiles.length > 0) { e.preventDefault(); pasted.current(tiles, false); }
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('paste', onPaste);
    return () => { typed.current = ''; window.removeEventListener('keydown', onKey); window.removeEventListener('paste', onPaste); };
  }, [editing]);
}
