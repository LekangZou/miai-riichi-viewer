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
import type React from 'react';

import {
  STATS_RANGES,
  STATS_VERSIONS,
  type ActionTraffic,
  type LatencySnapshot,
  type LeftOut,
  type MeanCi,
  type ModeSummary,
  type PlayerWin,
} from '../generated/sharedContract.js';
import type { Series } from '../series.js';
import type { StatsRange, StatsVersion } from './payload.js';

/* The dashboard's figures and text, worked out in the page from the payload: the filters' readings, formats and
 * labels, axis ticks, intervals and the shapes the charts draw. Nothing here reads the page or draws. */

export function isStatsRange(value: string | null): value is StatsRange {
  return value !== null && (STATS_RANGES as readonly string[]).includes(value);
}

export function isStatsVersion(value: string | null): value is StatsVersion {
  return value !== null && (STATS_VERSIONS as readonly string[]).includes(value);
}

export const VERSION_LABELS: Record<StatsVersion, string> = { current: 'Current version', all: 'All versions' };

/** The table mode the dashboard shows: the chosen one where the payload has it, else the payload's first; none where the
 * payload has no mode. */
export function activeModeKey(modes: ModeSummary[], chosen: string | null): string | null {
  return modes.find(m => m.key === chosen)?.key ?? modes[0]?.key ?? null;
}

/** What the people-only line says the figures leave out, over the payload's range. */
export function leftOutText(leftOut: LeftOut, many: string, range: StatsRange): string {
  return leftOut.hands === 0
    ? `No ${many} from scripts (${rangeLabel(range).toLowerCase()}).`
    : `Left out: ${fmtInt(leftOut.hands)} ${many} at ${fmtInt(leftOut.sessions)} tables that scripts played (${rangeLabel(range).toLowerCase()}).`;
}

export function fmtInt(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '—';
  return Math.round(value).toLocaleString('en-US');
}

export function fmtPct(fraction: number | null | undefined, digits = 1): string {
  if (fraction == null || !Number.isFinite(fraction)) return '—';
  return `${(fraction * 100).toFixed(digits)}%`;
}

export function fmtSigned(value: number | null | undefined, digits = 2): string {
  if (value == null || !Number.isFinite(value)) return '—';
  const magnitude = Math.abs(value);
  if (Number(magnitude.toFixed(digits)) === 0) return (0).toFixed(digits);
  const text = magnitude.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${value > 0 ? '+' : '−'}${text}`;
}

export function fmtNumber(value: number | null | undefined, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return '—';
  return value.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function fmtMs(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '—';
  if (value >= 1000) return `${(value / 1000).toFixed(2)} s`;
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ms`;
}

export function fmtBytes(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '—';
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB'];
  let scaled = value / 1024;
  let unit = 0;
  while (scaled >= 1024 && unit < units.length - 1) {
    scaled /= 1024;
    unit += 1;
  }
  return `${scaled.toFixed(scaled < 10 ? 1 : 0)} ${units[unit]}`;
}

export function fmtDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const days = Math.floor(s / 86400);
  const hours = Math.floor((s % 86400) / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

export function fmtRelative(iso: string | null | undefined, now: Date): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const seconds = (now.getTime() - date.getTime()) / 1000;
  if (seconds < 90) return 'just now';
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  if (seconds < 86400 * 2) return `${Math.round(seconds / 3600)} h ago`;
  return `${Math.round(seconds / 86400)} days ago`;
}

export function fmtTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const hh = String(date.getUTCHours()).padStart(2, '0');
  const mm = String(date.getUTCMinutes()).padStart(2, '0');
  return `${hh}:${mm} UTC`;
}

export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function rangeLabel(range: StatsRange): string {
  if (range === 'all') return 'All time';
  const days = range.match(/^(\d+)d$/);
  return days ? `${days[1]} days` : range;
}

/** Round axis ticks (steps of 1, 2, 2.5 or 5 × 10^k) spanning the data and 0. */
export function niceTicks(values: number[], target = 5): number[] {
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  if (hi === lo) return [0, 1];
  const raw = (hi - lo) / target;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * magnitude).find(candidate => candidate >= raw) ?? 10 * magnitude;
  const first = Math.floor(lo / step);
  const last = Math.ceil(hi / step);
  const ticks: number[] = [];
  for (let i = first; i <= last; i += 1) ticks.push(Number((i * step).toPrecision(12)));
  return ticks;
}

function tickText(value: number): string {
  return Math.abs(value) >= 1000 ? value.toLocaleString('en-US') : String(value);
}

/** Axis width that fits the longest tick label: a fixed width clipped
 * five-digit totals like "10,000" (about 7px per 11px glyph, plus padding). */
const AXIS_MIN_WIDTH = 52;

export function yAxisProps(values: number[]): {
  ticks: number[];
  domain: [number, number];
  tickFormatter: (value: number) => string;
  width: number;
} {
  const ticks = niceTicks(values);
  const longest = Math.max(...ticks.map(tick => tickText(tick).length));
  return {
    ticks,
    domain: [ticks[0], ticks[ticks.length - 1]],
    tickFormatter: tickText,
    width: Math.max(AXIS_MIN_WIDTH, 24 + 7 * longest),
  };
}

/** A pale band the given error either side of a bar's end. Percentages of the track, offset from the middle: a left
 * track's near edge is its right one. */
export function mirrorBand(end: number, error: number, left: boolean, background: string): React.CSSProperties {
  const near = Math.min(100, Math.max(0, end - error));
  const far = 100 - Math.min(100, end + error);
  return { background, inset: left ? `0 ${near}% 0 ${far}%` : `0 ${far}% 0 ${near}%` };
}

/** The Sessions figure's line: the median session's length in records. */
export function sessionMedianText(median: number | null, noun: { one: string; many: string }): string {
  return median == null ? '—' : `median ${fmtNumber(median, median % 1 === 0 ? 0 : 1)} ${median === 1 ? noun.one : noun.many} per session`;
}

/** A rate's 95% interval in percent. */
export function rateIntervalText(rate: PlayerWin): string {
  return rate.ci95_low == null ? '—' : `95% CI ${fmtPct(rate.ci95_low)}–${fmtPct(rate.ci95_high)}`;
}

export function ciText(value: MeanCi, digits: number): string {
  if (value.ci95_low == null || value.ci95_high == null) return '';
  return `${fmtSigned(value.ci95_low, digits)} … ${fmtSigned(value.ci95_high, digits)}`;
}

export function followedShare(day: { followed: number | null; departed: number | null }): string {
  if (day.followed === null || day.departed === null) return 'follow data unavailable';
  const seen = day.followed + day.departed;
  return seen ? `${fmtPct(day.followed / seen, 0)} followed` : "none followed yet";
}

export function latencySub(latency: LatencySnapshot): string {
  return `p90 ${fmtMs(latency.p90_ms)} · p99 ${fmtMs(latency.p99_ms)} · max ${fmtMs(latency.max_ms)}`;
}

/** Every POST /api/act this process has finished, whatever its answer. */
export function actionApiTotal(api: ActionTraffic): number {
  return api.completed + api.invalid_infosets + api.failed + api.queue_rejections + api.cancelled;
}

/** A rate per minute over the last 15 minutes. */
export function rateText(perMinute: number): string {
  return `${perMinute < 10 ? perMinute.toFixed(1) : Math.round(perMinute)}/min (15 min)`;
}

/** A day's bar label, its UTC date: "Jul 16". */
export function dayLabel(date: string): string {
  return fmtDate(`${date}T00:00:00Z`);
}

/** An hour's bar label, its UTC date and hour: "Jul 16 09h". */
export function hourLabel(hour: string): string {
  const date = new Date(hour);
  return `${fmtDate(hour)} ${String(date.getUTCHours()).padStart(2, '0')}h`;
}

/** How much of the hue a heatmap cell mixes in, in percent: none for an empty cell, else 12 to 100 by the square root of
 * its share of the fullest cell. */
export function heatLevel(count: number, max: number): number {
  return count === 0 ? 0 : 12 + Math.round(88 * Math.sqrt(count / max));
}

export interface TimeBucket {
  /** Axis text; may be empty to thin the ticks. */
  tick: string;
  /** Tooltip heading, e.g. "17:00–18:00 EST". */
  title: string;
  counts: Record<string, number>;
}

/** A bucket's whole: its counts of the series given. */
export function bucketTotal(bucket: TimeBucket, series: Series[]): number {
  return series.reduce((s, one) => s + (bucket.counts[one.key] ?? 0), 0);
}

/** The topmost series each bucket holds anything of, which takes the bar's rounded end; -1 where it holds nothing. */
export function topSeries(buckets: TimeBucket[], series: Series[]): number[] {
  return buckets.map(bucket => {
    for (let i = series.length - 1; i >= 0; i -= 1) if ((bucket.counts[series[i].key] ?? 0) > 0) return i;
    return -1;
  });
}

/** One category of two series (player vs Miai): each side's count and its share of that side's own total. */
export interface PairedShare {
  label: string;
  player: number;
  miai: number;
  playerCount: number;
  miaiCount: number;
}

/** Each category as shares of each series' own total, so different sample sizes compare fairly; none where neither
 * series counted anything. */
export function pairedShares(categories: string[], player: number[], miai: number[]): PairedShare[] | null {
  const playerTotal = player.reduce((a, b) => a + b, 0);
  const miaiTotal = miai.reduce((a, b) => a + b, 0);
  if (playerTotal === 0 && miaiTotal === 0) return null;
  return categories.map((label, i) => ({
    label,
    player: playerTotal ? player[i] / playerTotal : 0,
    miai: miaiTotal ? miai[i] / miaiTotal : 0,
    playerCount: player[i],
    miaiCount: miai[i],
  }));
}

/** A ring's slices, clockwise from the top, of the parts that count anything: each one's SVG path between the radii
 * `inner` and `outer` round (middle, middle), or none for a part that is the whole, which has no ends for an arc to
 * join and is the ring itself. */
export function ringSlices<P extends { count: number }>(
  parts: P[],
  middle: number,
  outer: number,
  inner: number,
): { part: P; path: string | null }[] {
  const total = parts.reduce((sum, part) => sum + part.count, 0);
  const point = (radius: number, angle: number): string => `${(middle + radius * Math.cos(angle)).toFixed(2)},${(middle + radius * Math.sin(angle)).toFixed(2)}`;
  let angle = -Math.PI / 2;
  return parts.filter(part => part.count > 0).map(part => {
    if (part.count === total) return { part, path: null };
    const sweep = (2 * Math.PI * part.count) / total;
    const from = angle;
    const to = angle + sweep;
    angle += sweep;
    const large = sweep > Math.PI ? 1 : 0;
    return {
      part,
      path: `M${point(outer, from)}A${outer},${outer} 0 ${large} 1 ${point(outer, to)}L${point(inner, to)}A${inner},${inner} 0 ${large} 0 ${point(inner, from)}Z`,
    };
  });
}

/** The line under a span's ring: the addresses counted once over the span, a dash where the span reaches past what is
 * kept. */
export function usersText(users: number | null): string {
  return `${users === null ? '—' : fmtInt(users)} ${users === 1 ? 'user' : 'users'}`;
}

/** A 0–1 fraction as the width of a bar on its track, held to the track. */
export function meterWidth(fraction: number): string {
  return `${Math.max(0, Math.min(1, fraction)) * 100}%`;
}

/** One figure of two sides, each in its own format and with its error, empty where none is known. */
export interface MirrorRow {
  label: string;
  left: number | null;
  right: number | null;
  leftError: number | null;
  rightError: number | null;
  leftText: string;
  rightText: string;
  leftErrorText: string;
  rightErrorText: string;
}

/** A mirror row's bars in percent of their tracks: each side's share of the row's whole, and the error either side of
 * its end where the row has one (none for a missing or zero error, or a row of nothing). */
export function mirrorWidths(row: MirrorRow): { left: number; right: number; leftError: number | null; rightError: number | null } {
  const whole = Math.abs(row.left ?? 0) + Math.abs(row.right ?? 0);
  const percent = (value: number | null): number => (whole > 0 ? (Math.abs(value ?? 0) / whole) * 100 : 0);
  return {
    left: percent(row.left),
    right: percent(row.right),
    leftError: row.leftError && whole > 0 ? percent(row.leftError) : null,
    rightError: row.rightError && whole > 0 ? percent(row.rightError) : null,
  };
}

/** A lead bar's reading: the lead, whether the left side leads, and in percent of the scale either way the bar's end
 * (at most the whole track) and the error either side of it. */
export function leadBarReading(lead: number | null, error: number | null, scale: number): {
  lead: number;
  left: boolean;
  end: number;
  error: number;
} {
  const value = lead ?? 0;
  const percent = (amount: number): number => (amount / scale) * 100;
  return { lead: value, left: value > 0, end: Math.min(100, percent(Math.abs(value))), error: percent(error ?? 0) };
}
