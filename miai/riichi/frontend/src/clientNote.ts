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
// What the human check carries for the server besides its verdict (miai/riichi/server/signals.py): the browser's time
// zone and its UTC offset in minutes, east positive, as `<zone>|<offset>` in hex, since Turnstile's cData takes only
// letters, digits, `_` and `-`, at most 255 of them.

export function clientNote(zone: string, offsetEast: number): string {
  const text = `${zone}|${Math.round(offsetEast)}`;
  return Array.from(new TextEncoder().encode(text), byte => byte.toString(16).padStart(2, '0')).join('').slice(0, 254);
}

/** This browser's note, or undefined when it cannot say. */
export function browserNote(): string | undefined {
  try {
    return clientNote(Intl.DateTimeFormat().resolvedOptions().timeZone ?? '', -new Date().getTimezoneOffset());
  } catch {
    return undefined;
  }
}
