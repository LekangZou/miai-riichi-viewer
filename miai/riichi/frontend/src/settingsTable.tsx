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
import { ErrorBubble } from '@miai/ui';
import '@miai/ui/table.css';
import './settings-table.css';

/** A list of the desktop pages (the settings' models and sounds, the game library) in one box drawn as a field is:
 *  the dashboards' table (.dash-table) under a head that stays, a fixed number of rows in view however many there are
 *  (fewer leave the rest empty, more scroll inside on the page's thin bar, its gutter kept so the columns never move).
 *  Every row is one line, taller than the buttons it may hold. `widths` gives each column's width, null to take what
 *  the others leave; `head` is the caller's row of <th>s, or null for a list of one column that its field's label
 *  names, the box then holding the rows alone. An error floats in the shared bubble under the box, holding no room. The
 *  ref is the scrolling body, for bringing a row into view. */
export const SettingsTable = React.forwardRef(function SettingsTable(
  props: { widths: (string | null)[]; head: React.ReactNode | null; rows: number; error: string | null; children: React.ReactNode },
  ref: React.ForwardedRef<HTMLDivElement>,
): JSX.Element {
  return (
    <div className="settings-table-box">
      <div className="settings-table-body" ref={ref}
        style={{ '--settings-table-rows': props.rows, '--settings-table-head': props.head === null ? 0 : 1 } as React.CSSProperties}>
        <table className="dash-table settings-table">
          <colgroup>{props.widths.map((width, i) => <col key={i} style={width === null ? undefined : { width }} />)}</colgroup>
          {props.head !== null && <thead>{props.head}</thead>}
          <tbody>{props.children}</tbody>
        </table>
      </div>
      {props.error !== null && <ErrorBubble text={props.error} />}
    </div>
  );
});
