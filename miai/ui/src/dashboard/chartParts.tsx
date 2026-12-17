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

export const AXIS_TICK = { fill: 'var(--text-secondary)' }; // its size: .recharts-cartesian-axis-tick-value in dashboard.css
export const MARGIN = { top: 8, right: 12, bottom: 0, left: -12 };

/** A chart's hover box: a heading in the quiet ink, then a row per figure, its name left and its value right. */
export function TooltipBox(props: {
  active?: boolean;
  label?: React.ReactNode;
  rows: { label: string; value: string; color?: string }[];
}): JSX.Element | null {
  if (!props.active) return null;
  return (
    <div className="dash-tooltip">
      {props.label != null && <div className="dash-tooltip-label">{props.label}</div>}
      {props.rows.map(row => (
        <div key={row.label} className="dash-tooltip-row">
          {row.color && <span className="dash-legend-swatch" style={{ background: row.color }} />}
          <span>{row.label}</span>
          <strong>{row.value}</strong>
        </div>
      ))}
    </div>
  );
}

export function EmptyChart(props: { text?: string; height?: number }): JSX.Element {
  return (
    <div className="dash-empty" style={props.height === undefined ? undefined : { height: props.height }}>
      {props.text ?? 'No data in this range yet.'}
    </div>
  );
}
