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
/** Signed histogram bands for the dashboards' per-hand edge charts.
 *
 * The server sends exact value counts (`[[value, count], ...]`); each game
 * picks positive band edges that suit its scoring: unit steps for Guan Dan
 * levels, width-4 IMP bands for bridge, power-of-two bands for Dou Dizhu's
 * multiplicative stakes. Bands are half-open on the magnitude, `(lo, hi]`,
 * mirrored for negatives around a dedicated zero band, with open tails so an
 * outlier moves the bar it lands in rather than the whole axis. */

export interface Band {
  label: string;
  count: number;
  /** -1 = Miai behind, 0 = tie, 1 = Miai ahead (drives the bar colour). */
  sign: -1 | 0 | 1;
}

export function signedBands(counts: [number, number][], edges: number[]): Band[] {
  if (edges.length === 0 || edges.some((edge, i) => edge <= 0 || (i > 0 && edge <= edges[i - 1]))) {
    throw new Error(`Band edges must be positive and increasing, got ${edges.join(',')}`);
  }
  const bandCount = (sign: -1 | 1, lo: number, hi: number): number => counts
    .filter(([value]) => value !== 0 && Math.sign(value) === sign
      && Math.abs(value) > lo && Math.abs(value) <= hi)
    .reduce((total, [, count]) => total + count, 0);
  // Labels read left to right along the axis: "+3…+4", and "−4…−3".
  const span = (lo: number, hi: number, sign: '+' | '−'): string => {
    if (hi - lo === 1) return `${sign}${hi}`;
    return sign === '+' ? `+${lo + 1}…+${hi}` : `−${hi}…−${lo + 1}`;
  };
  const top = edges[edges.length - 1];
  const positive: Band[] = edges.map((hi, i) => {
    const lo = i === 0 ? 0 : edges[i - 1];
    return { label: span(lo, hi, '+'), sign: 1, count: bandCount(1, lo, hi) };
  });
  positive.push({ label: `≥ +${top + 1}`, sign: 1, count: bandCount(1, top, Infinity) });
  const negative: Band[] = edges.map((hi, i) => {
    const lo = i === 0 ? 0 : edges[i - 1];
    return { label: span(lo, hi, '−'), sign: -1 as const, count: bandCount(-1, lo, hi) };
  });
  negative.push({ label: `≤ −${top + 1}`, sign: -1, count: bandCount(-1, top, Infinity) });
  const zero: Band = {
    label: '0',
    sign: 0,
    count: counts.filter(([value]) => value === 0).reduce((total, [, count]) => total + count, 0),
  };
  return [...negative.reverse(), zero, ...positive];
}

/** Drop empty bands from the outer ends only, so the axis spans the data
 * without hiding an interior gap. */
export function trimEmptyTails(bands: Band[]): Band[] {
  let start = 0;
  let end = bands.length;
  while (start < end && bands[start].count === 0 && bands[start].sign !== 0) start += 1;
  while (end > start && bands[end - 1].count === 0 && bands[end - 1].sign !== 0) end -= 1;
  return bands.slice(start, end);
}
