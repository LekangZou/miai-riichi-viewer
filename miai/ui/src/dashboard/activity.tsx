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
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { AXIS_TICK, EmptyChart, MARGIN, TooltipBox } from './chartParts';
import { MIAI_COLOR } from './colors';
import { dayLabel, fmtInt, heatLevel, hourLabel, yAxisProps } from './figures';
import type { ModeBlock } from './payload';

export function DailyChart(props: {
  daily: ModeBlock<unknown>['activity']['daily'];
  dataKey: 'hands' | 'sessions';
  noun: string;
  color: string;
}): JSX.Element {
  const total = props.daily.reduce((sum, day) => sum + day[props.dataKey], 0);
  if (total === 0) return <EmptyChart />;
  const data = props.daily.map(day => ({ ...day, label: dayLabel(day.date) }));
  return (
    <ResponsiveContainer width="100%" height={180}>
      <BarChart data={data} margin={MARGIN} barCategoryGap={1}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} minTickGap={24} />
        <YAxis {...yAxisProps(props.daily.map(day => day[props.dataKey]))} tick={AXIS_TICK} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ fill: 'var(--chart-hover)' }}
          content={({ active, payload }) => {
            const day = payload?.[0]?.payload as typeof data[number] | undefined;
            return (
              <TooltipBox
                active={active && day !== undefined}
                label={day ? `${day.date} (UTC)` : undefined}
                rows={day ? [{ label: props.noun, value: fmtInt(day[props.dataKey]), color: props.color }] : []}
              />
            );
          }}
        />
        <Bar dataKey={props.dataKey} fill={props.color} maxBarSize={24} radius={[3, 3, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function HourlyChart(props: { hourly: ModeBlock<unknown>['activity']['hourly_7d']; noun: string }): JSX.Element {
  const total = props.hourly.reduce((sum, hour) => sum + hour.hands, 0);
  if (total === 0) return <EmptyChart text="Nothing in the last 7 days." />;
  const data = props.hourly.map(hour => ({ ...hour, label: hourLabel(hour.hour) }));
  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={data} margin={MARGIN} barCategoryGap={0}>
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: 'var(--chart-grid)' }} minTickGap={32} />
        <YAxis {...yAxisProps(props.hourly.map(hour => hour.hands))} tick={AXIS_TICK} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ fill: 'var(--chart-hover)' }}
          content={({ active, payload }) => {
            const hour = payload?.[0]?.payload as typeof data[number] | undefined;
            return (
              <TooltipBox
                active={active && hour !== undefined}
                label={hour ? `${hour.label} UTC` : undefined}
                rows={hour ? [
                  { label: props.noun, value: fmtInt(hour.hands), color: MIAI_COLOR },
                  { label: 'Sessions', value: fmtInt(hour.sessions) },
                ] : []}
              />
            );
          }}
        />
        <Bar dataKey="hands" fill={MIAI_COLOR} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/** Weekday × hour-of-day heatmap (UTC), one hue light → dark. */
export function WeekdayHourHeatmap(props: { grid: number[][]; noun: string }): JSX.Element {
  const max = Math.max(0, ...props.grid.flat());
  if (max === 0) return <EmptyChart />;
  return (
    <div className="dash-heatmap" role="table" aria-label={`${props.noun} by weekday and hour, UTC`}>
      <div className="dash-heatmap-row" role="row">
        <span className="dash-heatmap-day" />
        {Array.from({ length: 24 }, (_, hour) => (
          <span key={hour} className="dash-heatmap-hour" role="columnheader">
            {hour % 3 === 0 ? String(hour).padStart(2, '0') : ''}
          </span>
        ))}
      </div>
      {props.grid.map((row, day) => (
        <div key={WEEKDAYS[day]} className="dash-heatmap-row" role="row">
          <span className="dash-heatmap-day" role="rowheader">{WEEKDAYS[day]}</span>
          {row.map((count, hour) => {
            const level = heatLevel(count, max);
            const text = `${WEEKDAYS[day]} ${String(hour).padStart(2, '0')}:00 UTC — ${fmtInt(count)} ${props.noun.toLowerCase()}`;
            return (
              <span
                key={hour}
                role="cell"
                className="dash-heatmap-cell"
                title={text}
                aria-label={text}
                style={{ background: level === 0 ? undefined : `color-mix(in oklab, ${MIAI_COLOR} ${level}%, var(--bg-panel))` }}
              />
            );
          })}
        </div>
      ))}
      <div className="dash-heatmap-scale">
        <span>0</span>
        <span className="dash-heatmap-ramp" />
        <span>{fmtInt(max)}</span>
      </div>
    </div>
  );
}
