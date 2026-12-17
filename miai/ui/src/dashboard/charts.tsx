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
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import type { Series } from '../series';
import { signedBands, trimEmptyTails, type Band } from '../statsBands';
import { AXIS_TICK, EmptyChart, MARGIN, TooltipBox } from './chartParts';
import { MIAI_COLOR, NEUTRAL_COLOR, PLAYER_COLOR } from './colors';
import {
  bucketTotal,
  fmtInt,
  fmtPct,
  fmtSigned,
  pairedShares,
  topSeries,
  yAxisProps,
  type PairedShare,
  type TimeBucket,
} from './figures';
import type { SeriesPoint } from './payload';

export function LineSeriesChart(props: {
  points: SeriesPoint[];
  valueLabel: string;
  xLabel: string;
  digits?: number;
  reference?: number | null;
  height?: number;
}): JSX.Element {
  if (props.points.length === 0) return <EmptyChart />;
  const digits = props.digits ?? 1;
  return (
    <ResponsiveContainer width="100%" height={props.height ?? 220}>
      <LineChart data={props.points} margin={MARGIN}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="hand" type="number" domain={['dataMin', 'dataMax']} tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} />
        <YAxis {...yAxisProps(props.points.map(point => point.value))} tick={AXIS_TICK} tickLine={false} axisLine={false} />
        <ReferenceLine y={0} stroke="var(--text-secondary)" strokeWidth={1} />
        {props.reference != null && Number.isFinite(props.reference) && (
          <ReferenceLine className="dash-reference" y={props.reference} stroke={MIAI_COLOR} strokeWidth={1} />
        )}
        <Tooltip
          cursor={{ stroke: 'var(--text-secondary)', strokeWidth: 1 }}
          content={({ active, payload }) => {
            const point = payload?.[0]?.payload as SeriesPoint | undefined;
            return (
              <TooltipBox
                active={active && point !== undefined}
                label={point ? `${props.xLabel} ${fmtInt(point.hand)}` : undefined}
                rows={point ? [{ label: props.valueLabel, value: fmtSigned(point.value, digits), color: MIAI_COLOR }] : []}
              />
            );
          }}
        />
        <Line
          type="monotone"
          dataKey="value"
          stroke={MIAI_COLOR}
          strokeWidth={2}
          dot={false}
          activeDot={{ r: 4, stroke: 'var(--bg-panel)', strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Per-hand edge histogram: Miai ahead (olive) / behind (navy) / tie (grey). */
export function EdgeDistributionChart(props: {
  counts: [number, number][];
  edges: number[];
  noun: string;
  height?: number;
}): JSX.Element {
  const bands = trimEmptyTails(signedBands(props.counts, props.edges));
  const total = bands.reduce((sum, band) => sum + band.count, 0);
  if (total === 0) return <EmptyChart />;
  const color = (band: Band): string => (
    band.sign > 0 ? MIAI_COLOR : band.sign < 0 ? PLAYER_COLOR : NEUTRAL_COLOR
  );
  return (
    <ResponsiveContainer width="100%" height={props.height ?? 220}>
      <BarChart data={bands} margin={MARGIN} barCategoryGap={2}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} />
        <YAxis {...yAxisProps(bands.map(band => band.count))} tick={AXIS_TICK} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ fill: 'var(--chart-hover)' }}
          content={({ active, payload }) => {
            const band = payload?.[0]?.payload as Band | undefined;
            return (
              <TooltipBox
                active={active && band !== undefined}
                label={band ? `Miai edge ${band.label}` : undefined}
                rows={band ? [{
                  label: props.noun,
                  value: `${fmtInt(band.count)} (${fmtPct(band.count / total)})`,
                  color: color(band),
                }] : []}
              />
            );
          }}
        />
        <Bar dataKey="count" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false}>
          {bands.map(band => <Cell key={band.label} fill={color(band)} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Single-series count bars (one hue — the categories are the subject only
 * by position, so colour carries nothing). */
export function CountBarChart(props: {
  data: { label: string; count: number }[];
  noun: string;
  color?: string;
  height?: number;
}): JSX.Element {
  const total = props.data.reduce((sum, item) => sum + item.count, 0);
  if (total === 0) return <EmptyChart />;
  const color = props.color ?? MIAI_COLOR;
  return (
    <ResponsiveContainer width="100%" height={props.height ?? 200}>
      <BarChart data={props.data} margin={MARGIN} barCategoryGap={2}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} />
        <YAxis {...yAxisProps(props.data.map(item => item.count))} tick={AXIS_TICK} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ fill: 'var(--chart-hover)' }}
          content={({ active, payload }) => {
            const item = payload?.[0]?.payload as { label: string; count: number } | undefined;
            return (
              <TooltipBox
                active={active && item !== undefined}
                label={item?.label}
                rows={item ? [{ label: props.noun, value: `${fmtInt(item.count)} (${fmtPct(item.count / total)})`, color }] : []}
              />
            );
          }}
        />
        <Bar dataKey="count" fill={color} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Counts over time, one stacked bar per bucket, the series in the order given (`seriesFor`). The buckets are the
 * axis: a span always holds the same number of them, whatever was counted, so the axis never moves with the data.
 * The parts of a bar touch, and only the bar's top is rounded. */
export function TimeBarChart(props: {
  buckets: TimeBucket[];
  series: Series[];
  height: number;
}): JSX.Element {
  const data = props.buckets.map((bucket, index) => ({ index, ...bucket, ...bucket.counts }));
  /** The topmost series a bucket holds anything of, which takes the bar's rounded end. */
  const top = topSeries(props.buckets, props.series);
  return (
    <ResponsiveContainer width="100%" height={props.height}>
      <BarChart data={data} margin={MARGIN} barCategoryGap={2}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="index" tickFormatter={(index: number) => data[index]?.tick ?? ''} interval={0} tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} />
        <YAxis
          {...yAxisProps(props.buckets.map(bucket => bucketTotal(bucket, props.series)))}
          allowDecimals={false}
          tick={AXIS_TICK}
          tickLine={false}
          axisLine={false}
        />
        <Tooltip
          cursor={{ fill: 'var(--chart-hover)' }}
          content={({ active, payload }) => {
            const bucket = payload?.[0]?.payload as (TimeBucket & { index: number }) | undefined;
            return (
              <TooltipBox
                active={active && bucket !== undefined}
                label={bucket?.title}
                rows={bucket ? props.series.map(series => ({
                  label: series.label,
                  value: fmtInt(bucket.counts[series.key] ?? 0),
                  color: series.color,
                })) : []}
              />
            );
          }}
        />
        {props.series.map((series, i) => (
          <Bar key={series.key} dataKey={series.key} stackId="time" fill={series.color} maxBarSize={28} isAnimationActive={false}>
            {data.map(bucket => <Cell key={bucket.index} radius={(top[bucket.index] === i ? [3, 3, 0, 0] : 0) as never} />)}
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Two series side by side per category (player vs Miai), as shares of each
 * series' own total so different sample sizes compare fairly. */
export function PairedShareChart(props: {
  categories: string[];
  player: number[];
  miai: number[];
  playerLabel: string;
  miaiLabel: string;
  height?: number;
}): JSX.Element {
  const data = pairedShares(props.categories, props.player, props.miai);
  if (data === null) return <EmptyChart />;
  return (
    <ResponsiveContainer width="100%" height={props.height ?? 200}>
      <BarChart data={data} margin={MARGIN} barGap={2} barCategoryGap="22%">
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} />
        <YAxis
          {...yAxisProps(data.flatMap(item => [item.player, item.miai]))}
          tickFormatter={(v: number) => fmtPct(v, 0)}
          tick={AXIS_TICK}
          tickLine={false}
          axisLine={false}
          width={52}
        />
        <Tooltip
          cursor={{ fill: 'var(--chart-hover)' }}
          content={({ active, payload }) => {
            const item = payload?.[0]?.payload as PairedShare | undefined;
            return (
              <TooltipBox
                active={active && item !== undefined}
                label={item?.label}
                rows={item ? [
                  { label: props.playerLabel, value: `${fmtPct(item.player)} (${fmtInt(item.playerCount)})`, color: PLAYER_COLOR },
                  { label: props.miaiLabel, value: `${fmtPct(item.miai)} (${fmtInt(item.miaiCount)})`, color: MIAI_COLOR },
                ] : []}
              />
            );
          }}
        />
        <Bar dataKey="player" fill={PLAYER_COLOR} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        <Bar dataKey="miai" fill={MIAI_COLOR} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
