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

import type { Series } from '../series';
import { fmtInt, fmtPct, ringSlices, usersText } from './figures';
import { Panel } from './layout';

/** One whole in its parts, as a ring with the whole's figure in the middle. The parts touch. */
export function Donut(props: {
  label: string;
  parts: (Series & { count: number })[];
  centre: React.ReactNode;
}): JSX.Element {
  const size = 104;
  const outer = 44;
  const inner = 27;
  const middle = size / 2;
  const total = props.parts.reduce((sum, part) => sum + part.count, 0);
  const slices = ringSlices(props.parts, middle, outer, inner).map(({ part, path }) => {
    const title = <title>{`${part.label}: ${fmtInt(part.count)} · ${fmtPct(part.count / total, 0)}`}</title>;
    // A part that is the whole has no ends for an arc to join: it is the ring itself.
    if (path === null) {
      return <circle key={part.key} cx={middle} cy={middle} r={(outer + inner) / 2} fill="none" stroke={part.color} strokeWidth={outer - inner}>{title}</circle>;
    }
    return (
      <path
        key={part.key}
        d={path}
        fill={part.color}
      >
        {title}
      </path>
    );
  });
  return (
    <svg
      className="dash-donut"
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={`${props.label}: ${props.parts.map(part => `${part.label} ${fmtInt(part.count)}`).join(', ')}`}
    >
      {total === 0 && <circle cx={middle} cy={middle} r={(outer + inner) / 2} fill="none" stroke="var(--bg-page)" strokeWidth={outer - inner} />}
      {slices}
      <text className="dash-donut-centre" x={middle} y={middle} textAnchor="middle" dominantBaseline="central">{props.centre}</text>
    </svg>
  );
}

/** A row of rings side by side, each with its name and a note under it. */
export function Donuts(props: {
  items: { key: string; label?: string; note?: string; centre: React.ReactNode; parts: (Series & { count: number })[] }[];
}): JSX.Element {
  return (
    <div className="dash-donuts">
      {props.items.map(item => (
        <figure key={item.key} className="dash-donut-item">
          <Donut label={item.label ?? item.key} parts={item.parts} centre={item.centre} />
          {(item.label !== undefined || item.note !== undefined) && (
            <figcaption>
              {item.label}
              {item.note !== undefined && <span className="dash-donut-note">{item.note}</span>}
            </figcaption>
          )}
        </figure>
      ))}
    </div>
  );
}

/** The names of a chart's series, with each one's share of the whole where counts are given. */
export function SeriesLegend(props: {
  parts: (Series & { count?: number | null })[];
  style?: React.CSSProperties;
}): JSX.Element {
  const total = props.parts.reduce((sum, part) => sum + (part.count ?? 0), 0);
  return (
    <div className="dash-legend dash-series-legend" style={props.style}>
      {props.parts.map(part => (
        <span key={part.key} className={`dash-legend-item${part.count === undefined ? '' : ' dash-legend-counted'}`}>
          <span className="dash-legend-swatch" style={{ background: part.color }} />
          {part.label}
          {part.count !== undefined && (
            <span className="dash-share-count">{part.count === null ? '—' : fmtPct(total ? part.count / total : 0, 0)}</span>
          )}
        </span>
      ))}
    </div>
  );
}

/** A span's whole beside its chart: the same series as a ring, the total in the middle, its users under it. */
export function SpanTotal(props: {
  /** The span, which is the panel's title: "24 hours". */
  title: string;
  label: string;
  parts: (Series & { count: number })[];
  /** Addresses counted once over the span; null where the span reaches past what is kept. Left out where none are counted. */
  users?: number | null;
}): JSX.Element {
  const total = props.parts.reduce((sum, part) => sum + part.count, 0);
  return (
    <Panel title={props.title} span={1}>
      <Donuts items={[{
        key: 'total',
        centre: fmtInt(total),
        parts: props.parts,
        note: props.users === undefined ? undefined : usersText(props.users),
      }]} />
      <SeriesLegend parts={props.parts} />
    </Panel>
  );
}
