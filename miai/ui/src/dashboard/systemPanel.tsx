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
import {
  actionApiTotal,
  fmtBytes,
  fmtDate,
  fmtDuration,
  fmtInt,
  fmtMs,
  fmtRelative,
  fmtTime,
  followedShare,
  latencySub,
  rateText,
} from './figures';
import { Kpi, KpiGrid } from './layout';
import type { StatsPayload, SystemSnapshot } from './payload';

export function SystemPanel(props: { system: SystemSnapshot; log: StatsPayload<unknown>['log']; now: Date }): JSX.Element {
  const { server, rooms, bot_decisions: decisions, bot_hands: hands, action_api: api, match_log: matchLog } = props.system;
  const apiTotal = actionApiTotal(api);
  return (
    <KpiGrid compact>
      <Kpi
        label="Uptime"
        value={fmtDuration(server.uptime_seconds)}
        sub={`since ${fmtDate(server.started_at)} ${fmtTime(server.started_at)}`}
      />
      <Kpi
        label="Memory"
        value={server.memory_rss_mb != null ? `${fmtInt(server.memory_rss_mb)} MB` : `${fmtInt(server.memory_peak_mb)} MB`}
        sub={server.memory_rss_mb != null ? `peak ${fmtInt(server.memory_peak_mb)} MB` : 'peak resident'}
      />
      <Kpi
        label="Tables open"
        value={fmtInt(rooms.rooms_in_memory)}
        sub={`${fmtInt(rooms.live_sessions)} with a player connected · ${fmtInt(rooms.connected_sockets)} sockets`}
      />
      <Kpi
        label="Bot tables queued"
        value={fmtInt(rooms.pending_bot_tables)}
        sub="baseline replays still playing out"
      />
      <Kpi
        label="Bot move time (p50)"
        value={fmtMs(decisions.p50_ms)}
        sub={`${latencySub(decisions)} · ${fmtInt(decisions.count)} moves, ${rateText(decisions.per_minute_15m)}`}
        title={`Pure inference time per bot decision over the last ${fmtInt(decisions.window)} decisions (excludes the deliberate thinking pause).`}
      />
      {hands != null && (
        <Kpi
          label="Hands in memory"
          value={`${fmtInt(hands.resident)} / ${fmtInt(hands.capacity)}`}
          sub={`${fmtInt(hands.rebuilt)} replayed after being dropped`}
          title="Hands whose bot state is held in memory, out of how many fit. A hand dropped while still in play is replayed from its first move on its next bot decision; a count that keeps rising means the limit is too small for the tables in play."
        />
      )}
      <Kpi
        label="Action API requests"
        value={fmtInt(apiTotal)}
        sub={`${fmtInt(api.completed)} ok · ${fmtInt(api.invalid_infosets)} invalid · ${fmtInt(api.failed)} failed · ${fmtInt(api.queue_rejections)} queue full · ${fmtInt(api.pending)} in flight`}
        title="POST /api/act since this server process started."
      />
      <Kpi
        label="Action API latency (p50)"
        value={fmtMs(api.latency.p50_ms)}
        sub={`${latencySub(api.latency)} · ${rateText(api.latency.per_minute_15m)}`}
        title="End-to-end response time including queue wait, successful requests only."
      />
      <Kpi
        label="Action API, 24 hours"
        value={fmtInt(api.last_24h.calls)}
        sub={`${fmtInt(api.last_24h.addresses)} addresses · ${followedShare(api.last_24h)}`}
        title="POST /api/act in the last 24 hours and the addresses it came from. Followed: of the answers a later query went on from, how many it played as answered. Answers no later query went on from are not counted."
      />
      <Kpi
        label="Match log"
        value={matchLog.configured ? fmtBytes(matchLog.size_bytes) : 'Off'}
        sub={matchLog.configured
          ? `${fmtInt(props.log.records)} records · last write ${fmtRelative(matchLog.modified_at, props.now)}${props.log.malformed_lines ? ` · ${fmtInt(props.log.malformed_lines)} unreadable lines` : ''}`
          : 'this process keeps no match history'}
      />
      <Kpi label="Stats query" value={fmtMs(props.log.compute_ms)} sub="aggregation time for this page" />
    </KpiGrid>
  );
}
