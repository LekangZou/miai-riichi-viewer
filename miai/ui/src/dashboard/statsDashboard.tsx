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

import { ServerError } from '../api';
import {
  activeModeKey,
  fmtInt,
  fmtTime,
  isStatsRange,
  isStatsVersion,
  leftOutText,
  rangeLabel,
  VERSION_LABELS,
} from './figures';
import { DashboardHeader, Segmented } from './layout';
import { ModeView } from './modeView';
import type { ModeBlock, StatsPayload, StatsQuery, StatsRange, StatsVersion } from './payload';

export interface StatsDashboardProps<G> {
  /** Game name as players read it, e.g. "Guan Dan". */
  gameName: string;
  navigate: (path: string) => void;
  /** What one logged record is called ("hand" / "board"). */
  noun: { one: string; many: string };
  /** Positive band edges for the per-hand edge histogram. */
  edgeBands: number[];
  /** Decimal places for the per-hand edge. */
  edgeDigits?: number;
  /** Label for `player_result > 0` in this game, e.g. "Player team win rate". */
  playerWinLabel: string;
  playerWinHint: string;
  /** Explains, in the game's terms, what the baseline table is. */
  baselineHint: React.ReactNode;
  gameSectionTitle: string;
  renderGame: (game: G, block: ModeBlock<G>) => React.ReactNode;
  /** The game's `GET /api/stats`, through its typed routes. */
  load: (query: StatsQuery, signal: AbortSignal) => Promise<StatsPayload<G>>;
}

function readQuery(key: string): string | null {
  try {
    return new URLSearchParams(window.location.search).get(key);
  } catch {
    return null;
  }
}

function writeQuery(params: Record<string, string>): void {
  try {
    const url = new URL(window.location.href);
    for (const [key, value] of Object.entries(params)) url.searchParams.set(key, value);
    window.history.replaceState(window.history.state, '', url.toString());
  } catch {
    // A sandboxed frame may refuse history writes; the filters still work.
  }
}

const REFRESH_MS = 60_000;

export function StatsDashboard<G>(props: StatsDashboardProps<G>): JSX.Element {
  // A stale or hand-edited ?range= would only earn a 422 and a page with no
  // filter row to recover from, so anything unknown starts at all time.
  const [range, setRange] = React.useState<StatsRange>(() => {
    const query = readQuery('range');
    return isStatsRange(query) ? query : 'all';
  });
  // Like the range, an unknown ?version= starts at the current version.
  const [version, setVersion] = React.useState<StatsVersion>(() => {
    const query = readQuery('version');
    return isStatsVersion(query) ? query : 'current';
  });
  const [mode, setMode] = React.useState<string | null>(() => readQuery('mode'));
  const [data, setData] = React.useState<StatsPayload<G> | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [tick, setTick] = React.useState(0);

  const load = React.useRef(props.load);
  load.current = props.load;
  React.useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    load.current({ range, version }, controller.signal)
      .then(payload => {
        setData(payload);
        setError(null);
      })
      .catch(e => {
        if (controller.signal.aborted) return;
        setError(e instanceof ServerError ? `HTTP ${e.status}` : String(e instanceof Error ? e.message : e));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [range, version, tick]);

  React.useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState === 'visible') setTick(t => t + 1);
    }, REFRESH_MS);
    return () => window.clearInterval(id);
  }, []);

  const modes = data?.modes ?? [];
  const activeMode = activeModeKey(modes, mode);
  const block = activeMode !== null && data ? data.by_mode[activeMode] : null;

  function chooseRange(next: StatsRange): void {
    setRange(next);
    writeQuery({ range: next });
  }

  function chooseVersion(next: StatsVersion): void {
    setVersion(next);
    writeQuery({ version: next });
  }

  function chooseMode(next: string): void {
    setMode(next);
    writeQuery({ mode: next });
  }

  return (
    <div className="page page-dashboard">
      <DashboardHeader
        gameName={props.gameName}
        navigate={props.navigate}
        status={data && <span>Updated {fmtTime(data.generated_at)}</span>}
      />

      {data && (
        <p className="dash-hint dash-left-out">
          People only. {leftOutText(data.left_out, props.noun.many, data.range)}
        </p>
      )}

      {data && (
        <div className="dash-filters">
          {modes.length > 1 ? (
            <Segmented
              label="Table mode"
              value={activeMode ?? ''}
              onChange={chooseMode}
              options={modes.map(m => ({
                key: m.key,
                label: <>{m.label} <span className="dash-segment-count">{fmtInt(m.hands)}</span></>,
              }))}
            />
          ) : <span />}
          {/* Both fixed-width switches sit at the end, so the mode counts changing moves neither. */}
          <div className="dash-filters-end">
            <Segmented
              label="Version"
              value={version}
              onChange={chooseVersion}
              options={data.versions.map(v => ({ key: v, label: VERSION_LABELS[v] }))}
            />
            <Segmented
              label="Time range"
              value={range}
              onChange={chooseRange}
              options={data.ranges.map(r => ({ key: r, label: rangeLabel(r) }))}
            />
          </div>
        </div>
      )}

      {error && (
        <p className="dash-error">
          Could not load {rangeLabel(range).toLowerCase()} ({error}).
          {data && data.range !== range && <> Showing {rangeLabel(data.range).toLowerCase()} instead.</>}
        </p>
      )}
      {!error && !data && <p className="dash-hint">Loading…</p>}

      {data && block && (
        // Dimmed whenever the figures are not (yet) the selected range's:
        // while loading, after a failed request, or still showing another range or version.
        <div className={loading || error !== null || data.range !== range || data.version !== version ? 'dash-body dash-body-stale' : 'dash-body'}>
          <ModeView {...props} data={data} block={block} />
        </div>
      )}
    </div>
  );
}
