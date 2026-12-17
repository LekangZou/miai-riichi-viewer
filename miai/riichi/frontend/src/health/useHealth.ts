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
import { fetchHealth } from '@miai/ui';
import type { HealthPayload } from '@miai/ui';

// The shared status page (miai.moe/health) shows the service; the home page reads the same answer for its notice.
const POLL_MS = 60_000;

/** The service's health, asked at once and every minute. `failed`: no answer at all yet, or twice running, as one
 * miss is only a restart. */
export function useHealth(enabled: boolean): { health: HealthPayload | null; failed: boolean } {
  const [health, setHealth] = React.useState<HealthPayload | null>(null);
  const [failed, setFailed] = React.useState(false);
  React.useEffect(() => {
    if (!enabled) return undefined;
    let live = true;
    let misses = 0;
    let answered = false;
    const ask = (): void => {
      fetchHealth().then(
        answer => {
          if (!live) return;
          misses = 0;
          answered = true;
          setHealth(answer);
          setFailed(false);
        },
        () => {
          misses += 1;
          if (live && (!answered || misses >= 2)) setFailed(true);
        },
      );
    };
    ask();
    const timer = window.setInterval(ask, POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [enabled]);
  return { health, failed };
}
