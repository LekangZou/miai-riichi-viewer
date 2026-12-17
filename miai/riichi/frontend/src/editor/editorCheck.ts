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
import { checkEdit } from '../api';

type Answer = Awaited<ReturnType<typeof checkEdit>>;
type State = { status: 'idle' | 'checking' }
  | { status: 'checked'; conflict: Answer['conflict'] }
  | { status: 'failed'; error: unknown };

/** One position's validation request: a refused request says nothing about its legality. */
export function useEditorCheck(key: string, enabled: boolean, body: Parameters<typeof checkEdit>[0]): State & { retry: () => void } {
  const [attempt, setAttempt] = React.useState(0);
  const [answer, setAnswer] = React.useState<{ key: string; attempt: number; state: State } | null>(null);
  const retry = React.useCallback(() => setAttempt(value => value + 1), []);
  React.useEffect(() => {
    if (!enabled) return undefined;
    let active = true;
    const timer = window.setTimeout(() => {
      checkEdit(body).then(
        result => { if (active) setAnswer({ key, attempt, state: { status: 'checked', conflict: result.conflict } }); },
        error => { if (active) setAnswer({ key, attempt, state: { status: 'failed', error } }); },
      );
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key stands for body (the record names its seat); body is rebuilt every render, and re-running would restart the wait and drop answers.
  }, [key, enabled, attempt]);
  const state: State = !enabled ? { status: 'idle' }
    : answer?.key === key && answer.attempt === attempt ? answer.state : { status: 'checking' };
  return { ...state, retry };
}
