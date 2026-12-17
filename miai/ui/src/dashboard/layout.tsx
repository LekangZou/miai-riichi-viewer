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

export function DashboardSection(props: {
  title: string;
  hint?: React.ReactNode;
  children: React.ReactNode;
}): JSX.Element {
  return (
    <section className="dash-section">
      <h2 className="dash-section-title">{props.title}</h2>
      {props.hint && <p className="dash-hint">{props.hint}</p>}
      {props.children}
    </section>
  );
}

/** A stats page's head, the same on every game: the way back, the title and the status. */
export function DashboardHeader(props: {
  gameName: string;
  /** The page's own title, where it is not the game's stats. */
  title?: string;
  navigate: (path: string) => void;
  status: React.ReactNode;
}): JSX.Element {
  return (
    <>
      <nav className="markdown-back">
        <a href="/" onClick={e => { e.preventDefault(); props.navigate('/'); }}>← {props.gameName}</a>
      </nav>
      <header className="dash-header">
        <h1 className="dash-title">{props.title ?? `Miai ${props.gameName} Stats`}</h1>
        <div className="dash-updated">
          {props.status}
        </div>
      </header>
    </>
  );
}

export function KpiGrid(props: { children: React.ReactNode; compact?: boolean }): JSX.Element {
  return <div className={`dash-kpis${props.compact ? ' dash-kpis-compact' : ''}`}>{props.children}</div>;
}

export function Kpi(props: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  title?: string;
  children?: React.ReactNode;
}): JSX.Element {
  return (
    <div className="dash-kpi" title={props.title}>
      <div className="dash-kpi-label">{props.label}</div>
      <div className="dash-kpi-value">{props.value}</div>
      {props.children}
      {props.sub != null && <div className="dash-kpi-sub">{props.sub}</div>}
    </div>
  );
}

export function ChartGrid(props: { children: React.ReactNode }): JSX.Element {
  return <div className="dash-chart-grid">{props.children}</div>;
}

export function ChartCard(props: {
  title: string;
  subtitle?: React.ReactNode;
  wide?: boolean;
  legend?: { label: string; color: string }[];
  children: React.ReactNode;
}): JSX.Element {
  return (
    <figure className={`dash-card${props.wide ? ' dash-card-wide' : ''}`}>
      <figcaption className="dash-card-head">
        <span className="dash-card-title">{props.title}</span>
        {props.subtitle && <span className="dash-card-subtitle">{props.subtitle}</span>}
        {props.legend && (
          <span className="dash-legend">
            {props.legend.map(item => (
              <span key={item.label} className="dash-legend-item">
                <span className="dash-legend-swatch" style={{ background: item.color }} />
                {item.label}
              </span>
            ))}
          </span>
        )}
      </figcaption>
      <div className="dash-card-body">{props.children}</div>
    </figure>
  );
}

/** Four equal columns; every panel spans whole columns, so panels line up
 * from row to row. Two columns on a phone. */
export function PanelGrid(props: { children: React.ReactNode }): JSX.Element {
  return <div className="dash-grid">{props.children}</div>;
}

/** The one panel shell: a title row (with an optional figure or control on
 * the right) over its body. Panels in a grid row share the row's height. */
export function Panel(props: {
  title: string;
  span: 1 | 2 | 3 | 4;
  aside?: React.ReactNode;
  children: React.ReactNode;
}): JSX.Element {
  return (
    <section className={`dash-panel dash-span-${props.span}`} aria-label={props.title}>
      <header className="dash-panel-head">
        <h3 className="dash-panel-title">{props.title}</h3>
        {props.aside != null && <div className="dash-panel-aside">{props.aside}</div>}
      </header>
      <div className="dash-panel-body">{props.children}</div>
    </section>
  );
}

/** Segmented control used for the mode, version and range filters. */
export function Segmented<K extends string>(props: {
  label: string;
  options: { key: K; label: React.ReactNode }[];
  value: K;
  onChange: (key: K) => void;
}): JSX.Element {
  return (
    <div className="dash-segmented" role="tablist" aria-label={props.label}>
      {props.options.map(option => (
        <button
          key={option.key}
          type="button"
          role="tab"
          aria-selected={option.key === props.value}
          className={`dash-segment${option.key === props.value ? ' dash-segment-active' : ''}`}
          onClick={() => props.onChange(option.key)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
