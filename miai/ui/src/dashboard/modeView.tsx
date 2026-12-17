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
import { DailyChart, HourlyChart, WeekdayHourHeatmap } from './activity';
import { EmptyChart } from './chartParts';
import { CountBarChart, EdgeDistributionChart, LineSeriesChart } from './charts';
import { MIAI_COLOR, NEUTRAL_COLOR, PLAYER_COLOR } from './colors';
import { capitalize, ciText, fmtDate, fmtInt, fmtPct, fmtSigned, rateIntervalText, sessionMedianText } from './figures';
import { ChartCard, ChartGrid, DashboardSection, Kpi, KpiGrid } from './layout';
import type { ModeBlock, StatsPayload } from './payload';
import { OutcomeShareBar } from './readouts';
import type { StatsDashboardProps } from './statsDashboard';
import { SystemPanel } from './systemPanel';

export function ModeView<G>(props: StatsDashboardProps<G> & { data: StatsPayload<G>; block: ModeBlock<G> }): JSX.Element {
  const { data, block } = props;
  const { overview, performance } = block;
  const digits = props.edgeDigits ?? 2;
  const unit = data.unit;
  const noun = props.noun;
  const nounTitle = capitalize(noun.many);
  const now = new Date(data.generated_at);
  const edge = performance.edge;
  const empty = overview.hands === 0;
  const perSession = overview.hands_per_session_median;

  return (
    <>
      <KpiGrid>
        <Kpi
          label={nounTitle}
          value={fmtInt(overview.hands)}
          sub={`${fmtInt(overview.hands_last_24h)} in the last 24 h · ${fmtInt(overview.hands_last_7d)} in 7 days`}
        />
        <Kpi
          label="Sessions"
          value={fmtInt(overview.sessions)}
          sub={sessionMedianText(perSession, noun)}
          title="A session is one table (room)."
        />
        <Kpi
          label={`Miai edge per ${noun.one}`}
          value={<>{fmtSigned(edge.mean, digits)} <span className="dash-unit">{unit}</span></>}
          sub={edge.ci95_low == null ? 'not enough data for an interval' : `95% CI ${ciText(edge, digits)}`}
          title="Bot-table result minus the players' result on the same deal; positive = Miai played the seats better."
        />
        <Kpi label={`Result vs the bot table`} value={empty ? '—' : fmtPct(performance.outcome_shares.miai_better, 0)}>
          <OutcomeShareBar
            better={performance.outcome_shares.miai_better}
            tie={performance.outcome_shares.tie}
            worse={performance.outcome_shares.miai_worse}
          />
        </Kpi>
        <Kpi
          label={props.playerWinLabel}
          value={fmtPct(performance.player_win.rate)}
          sub={rateIntervalText(performance.player_win)}
          title={props.playerWinHint}
        />
        <Kpi
          label="Total Miai edge"
          value={<>{fmtSigned(performance.edge_total, 0)} <span className="dash-unit">{unit}</span></>}
          sub={overview.first_ts ? `since ${fmtDate(overview.first_ts)}` : '—'}
        />
      </KpiGrid>

      <DashboardSection title="Miai against the players" hint={props.baselineHint}>
        <ChartGrid>
          <ChartCard title={`Cumulative Miai edge (${unit})`} subtitle={`by ${noun.one}, oldest first`}>
            <LineSeriesChart points={performance.cumulative} valueLabel="Cumulative edge" xLabel={capitalize(noun.one)} digits={0} />
          </ChartCard>
          <ChartCard
            title={`Rolling mean edge (${unit} per ${noun.one})`}
            subtitle={performance.rolling.window ? `trailing ${fmtInt(performance.rolling.window)} ${noun.many}; faint line = overall mean` : undefined}
          >
            {performance.rolling.points.length === 0
              ? <EmptyChart text={`Needs at least 20 ${noun.many}.`} />
              : (
                <LineSeriesChart
                  points={performance.rolling.points}
                  valueLabel="Mean edge"
                  xLabel={capitalize(noun.one)}
                  digits={digits}
                  reference={edge.mean}
                />
              )}
          </ChartCard>
          <ChartCard
            title={`Edge per ${noun.one}`}
            wide
            legend={[
              { label: 'Miai better', color: MIAI_COLOR },
              { label: 'Same', color: NEUTRAL_COLOR },
              { label: 'Players better', color: PLAYER_COLOR },
            ]}
          >
            <EdgeDistributionChart counts={performance.edge_counts} edges={props.edgeBands} noun={nounTitle} />
          </ChartCard>
        </ChartGrid>
      </DashboardSection>

      <DashboardSection title={props.gameSectionTitle}>
        {props.renderGame(block.game, block)}
      </DashboardSection>

      <DashboardSection title="Activity" hint="Times are UTC. A session is one table.">
        <ChartGrid>
          <ChartCard title={`${nounTitle} per day`}>
            <DailyChart daily={block.activity.daily} dataKey="hands" noun={nounTitle} color={MIAI_COLOR} />
          </ChartCard>
          <ChartCard title="Sessions per day">
            <DailyChart daily={block.activity.daily} dataKey="sessions" noun="Sessions" color={PLAYER_COLOR} />
          </ChartCard>
          <ChartCard title="When people play" subtitle={`${noun.many} by weekday and hour`}>
            <WeekdayHourHeatmap grid={block.activity.weekday_hour} noun={nounTitle} />
          </ChartCard>
          <ChartCard
            title={`${nounTitle} per session`}
            subtitle={overview.single_hand_session_share == null ? undefined : `${fmtPct(overview.single_hand_session_share)} of sessions end after one ${noun.one}`}
          >
            <CountBarChart
              data={block.activity.session_lengths.map(band => ({ label: band.label, count: band.sessions }))}
              noun="Sessions"
              color={PLAYER_COLOR}
            />
          </ChartCard>
          <ChartCard title="Last 7 days, hourly" wide>
            <HourlyChart hourly={block.activity.hourly_7d} noun={nounTitle} />
          </ChartCard>
        </ChartGrid>
      </DashboardSection>

      <DashboardSection
        title="Server"
        hint="Live readings from the running server; they reset when it restarts. Everything above comes from the permanent hand record."
      >
        <SystemPanel system={data.system} log={data.log} now={now} />
      </DashboardSection>
    </>
  );
}
