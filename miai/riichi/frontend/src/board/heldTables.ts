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
/** What the server answered a seat given up (`leaveRoom`). */
export type Left = 'closed' | 'over' | 'gone';

/** The seats a browser keeps by room code, as the page's session store holds them. */
export interface HeldSeats {
  codes(): string[];
  load(code: string): { token: string } | null;
  clear(code: string): void;
}

/** This browser gives up the tables it holds a seat at, before it opens another: the server ends each one still in
 *  play at once, so its Miai seats are free for the next table. A table whose game is over stays, as its end, log and
 *  review are still read with the seat's token; one the server closed now, or no longer has, is forgotten here. The
 *  tables are asked together, so a browser that holds many old seats waits one answer's time, not one each. A leave
 *  that fails any other way is thrown once every table has answered, and the new table is not asked for. */
export async function leaveHeldTables(
  sessions: HeldSeats,
  leave: (code: string, token: string) => Promise<Left>,
  forget: (code: string) => void,
): Promise<void> {
  const answers = await Promise.allSettled(sessions.codes().map(async code => {
    const session = sessions.load(code);
    if (session === null) return;
    if (await leave(code, session.token) === 'over') return;
    sessions.clear(code);
    forget(code);
  }));
  const failed = answers.find(answer => answer.status === 'rejected');
  if (failed !== undefined) throw failed.reason;
}
