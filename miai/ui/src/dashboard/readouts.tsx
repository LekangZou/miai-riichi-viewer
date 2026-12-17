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

import { MIAI_COLOR, NEUTRAL_COLOR, PLAYER_COLOR } from './colors';
import { fmtInt, fmtPct, meterWidth } from './figures';
import { Panel } from './layout';

/** `plain` is a count's own bar (the first series colour); the others are the page's states. */
export type MeterTone = 'plain' | 'live' | 'done' | 'bad';

/** A one-column panel with a live reading: value, a 0–1 meter and a detail
 * line. Every part keeps its slot whatever it shows. */
export function Readout(props: {
  label: string;
  value: React.ReactNode;
  detail?: React.ReactNode;
  meter?: { fraction: number | null; tone: MeterTone; label: string };
}): JSX.Element {
  const fraction = props.meter?.fraction ?? null;
  return (
    <Panel title={props.label} span={1}>
      <div className="dash-readout-value">{props.value}</div>
      <div className={`dash-meter${props.meter === undefined ? ' dash-meter-none' : ''}`}>
        {props.meter && fraction !== null && (
          <span
            className={`dash-meter-fill dash-tone-${props.meter.tone}`}
            role="meter"
            aria-label={props.meter.label}
            aria-valuemin={0}
            aria-valuemax={1}
            aria-valuenow={fraction}
            style={{ width: meterWidth(fraction) }}
          />
        )}
      </div>
      <div className="dash-readout-detail">{props.detail ?? ' '}</div>
    </Panel>
  );
}

/** Label / figure rows, the figure right-aligned in tabular numerals. */
export function Ledger(props: {
  rows: { label: string; value: React.ReactNode; detail?: React.ReactNode }[];
}): JSX.Element {
  return (
    <dl className="dash-ledger">
      {props.rows.map(row => (
        <div key={row.label} className="dash-ledger-row">
          <dt>{row.label}</dt>
          <dd>
            <span className="dash-ledger-value">{row.value}</span>
            {row.detail != null && <span className="dash-ledger-detail">{row.detail}</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** One whole split into its parts, as a single bar with the counts under it. */
export function ShareBar(props: {
  label: string;
  parts: { key: string; label: string; count: number; color: string }[];
}): JSX.Element {
  const total = props.parts.reduce((sum, part) => sum + part.count, 0);
  return (
    <div className="dash-sharebar">
      <div
        className="dash-share-bar"
        role="img"
        aria-label={`${props.label}: ${props.parts.map(part => `${part.label} ${fmtInt(part.count)}`).join(', ')}`}
      >
        {total > 0 && props.parts.filter(part => part.count > 0).map(part => (
          <span key={part.key} style={{ flexGrow: part.count, background: part.color }} title={`${part.label}: ${fmtInt(part.count)}`} />
        ))}
      </div>
      <div className="dash-share-legend">
        {props.parts.map(part => (
          <span key={part.key} className="dash-legend-item">
            <span className="dash-legend-swatch" style={{ background: part.color }} />
            {part.label}
            <span className="dash-share-count">{fmtInt(part.count)}{total > 0 && ` · ${fmtPct(part.count / total, 0)}`}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Label / figure rows, each with one bar from the left on a 0–1 track; `band` shades a range behind the bar. */
export function MeterRows(props: {
  rows: { label: string; value: React.ReactNode; fraction: number | null; tone?: MeterTone; band?: [number, number] }[];
}): JSX.Element {
  return (
    <ul className="dash-meters">
      {props.rows.map(row => (
        <li key={row.label} className="dash-meter-row">
          <div className="dash-meter-line"><span>{row.label}</span><span>{row.value}</span></div>
          <div className="dash-meter-track">
            {row.band && <span className="dash-meter-band" style={{ left: meterWidth(row.band[0]), width: meterWidth(row.band[1] - row.band[0]) }} />}
            {row.fraction !== null && <span className={`dash-meter-fill dash-tone-${row.tone ?? 'plain'}`} style={{ width: meterWidth(row.fraction) }} />}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function OutcomeShareBar(props: {
  better: number | null;
  tie: number | null;
  worse: number | null;
}): JSX.Element | null {
  if (props.better == null || props.tie == null || props.worse == null) return null;
  const parts = [
    { key: 'better', value: props.better, color: MIAI_COLOR, label: 'Miai better' },
    { key: 'tie', value: props.tie, color: NEUTRAL_COLOR, label: 'Same result' },
    { key: 'worse', value: props.worse, color: PLAYER_COLOR, label: 'Players better' },
  ];
  return (
    <div className="dash-share">
      <div className="dash-share-bar" role="img" aria-label={parts.map(p => `${p.label} ${fmtPct(p.value)}`).join(', ')}>
        {parts.filter(p => p.value > 0).map(p => (
          <span key={p.key} style={{ flexGrow: p.value, background: p.color }} title={`${p.label}: ${fmtPct(p.value)}`} />
        ))}
      </div>
      <div className="dash-share-legend">
        {parts.map(p => (
          <span key={p.key} className="dash-legend-item">
            <span className="dash-legend-swatch" style={{ background: p.color }} />
            {p.label} {fmtPct(p.value, 0)}
          </span>
        ))}
      </div>
    </div>
  );
}

/** A rate for the players next to the same rate for Miai in the same seats,
 * as two meters on a shared 0–100% track. */
export function VersusTile(props: {
  label: string;
  player: number | null;
  miai: number | null;
  playerLabel?: string;
  miaiLabel?: string;
  sub?: React.ReactNode;
}): JSX.Element {
  const rows = [
    { key: 'player', label: props.playerLabel ?? 'Players', value: props.player, color: PLAYER_COLOR },
    { key: 'miai', label: props.miaiLabel ?? 'Miai', value: props.miai, color: MIAI_COLOR },
  ];
  return (
    <div className="dash-versus-tile">
      <div className="dash-versus-label">{props.label}</div>
      {rows.map(row => (
        <div key={row.key} className="dash-versus-row">
          <span>{row.label}</span>
          <span className="dash-versus-track">
            {row.value != null && (
              <span className="dash-versus-fill" style={{ width: meterWidth(row.value), background: row.color }} />
            )}
          </span>
          <span className="dash-versus-value">{fmtPct(row.value)}</span>
        </div>
      ))}
      {props.sub != null && <div className="dash-kpi-sub">{props.sub}</div>}
    </div>
  );
}

export function VersusGrid(props: { children: React.ReactNode }): JSX.Element {
  return <div className="dash-versus">{props.children}</div>;
}
