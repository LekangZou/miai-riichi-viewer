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
import { LeadBar, MirrorRows, fmtInt, fmtNumber, fmtPct, fmtSigned, type MeanCi, type MirrorRow } from '@miai/ui';
import '@miai/ui/dashboard.css';
import { getEvaluation } from '../api';
import type { Evaluation, EvaluationRow, EvaluationSide } from '../generated/contract';
import { STYLE_LETTERS } from '../review/review';

/** A duplicate evaluation of Miai against another bot as the server's evaluation.py makes it from the book, and its
 *  head: the two sides, the edge and the mean place, read from the middle out. /vs/<name> opens on it; /understand
 *  shows it as a link to that page. */

/* An evaluation (`Evaluation`, miai/riichi/wire.py): its two sides, the placement points, the sample, the edge and each
 * side's lone figure, the mean place, the sections of rows and the yaku; in an evaluation of Miai's styles, the same
 * games under each style's own places (`scorings`). */
export type { Evaluation };

/** How a row's figures read. */
type Kind = EvaluationRow['kind'];

export type Style = 'first' | 'balanced' | 'avoid_fourth';
export const STYLES: Style[] = ['first', 'balanced', 'avoid_fourth'];
// The seats' names at the live tables, which the style picks.
const SEATS: Readonly<Record<string, string>> = STYLE_LETTERS;

/** A style's letter in an address, ?points=a: the seat's name, small. */
export function styleLetter(style: Style): string {
  return SEATS[style].toLowerCase();
}

export function styleOfLetter(letter: string | null): Style | null {
  return STYLES.find(style => styleLetter(style) === letter) ?? null;
}

const PLACES = ['1st', '2nd', '3rd', '4th'];
/** The Placement section with each place's points beside its name, 1st: +90: where the page says what a pt is. */
export function withPlacementPoints(sections: Evaluation['sections'], points: number[]): Evaluation['sections'] {
  return sections.map(section => section.title !== 'Placement' ? section : {
    ...section,
    rows: section.rows.map(row => {
      const place = PLACES.indexOf(row.label);
      return place < 0 || points[place] === undefined ? row : { ...row, label: `${row.label}: ${fmtSigned(points[place], Number.isInteger(points[place]) ? 0 : 1)}` };
    }),
  });
}

function negated(value: MeanCi): MeanCi {
  const minus = (x: number | null): number | null => (x === null ? null : -x);
  return { mean: minus(value.mean), sem: value.sem, ci95_low: minus(value.ci95_high), ci95_high: minus(value.ci95_low) };
}

function swapped(row: EvaluationRow): EvaluationRow {
  return { ...row, left: row.right, right: row.left, left_error: row.right_error, right_error: row.left_error };
}

/** The evaluation read from the other side: every figure trades places, and the edge turns. */
function flipped(data: Evaluation): Evaluation {
  const sides = [data.sides[1], data.sides[0]];
  return {
    ...data,
    sides,
    edge: negated(data.edge),
    lone: [data.lone[1], data.lone[0]],
    mean_place: swapped(data.mean_place),
    sections: data.sections.map(section => ({ ...section, rows: section.rows.map(swapped) })),
    yaku: data.yaku.map(swapped),
    scorings: data.scorings?.map(scoring => ({ ...scoring, edge: negated(scoring.edge), lone: [scoring.lone[1], scoring.lone[0]] })),
  };
}

/** The styles an evaluation sets against each other, in the seats' order: the two whose places it is read under. */
export function stylesOf(data: Evaluation): Style[] {
  return STYLES.filter(style => data.sides.some(side => side.style === style));
}

/** The evaluation under a style's own places, that style's side on the left; an evaluation without them, as it is. */
export function scoredBy(data: Evaluation, style: Style): Evaluation {
  const scoring = data.scorings?.find(each => each.key === style);
  if (scoring === undefined) return data;
  const scored = { ...data, points: scoring.points, edge: scoring.edge, lone: scoring.lone, spread: scoring.spread };
  return data.sides[1].style === style ? flipped(scored) : scored;
}


const LEAD_SCALE = 10; // pt either way on the top bar
export const BAND_SEMS = 2; // standard errors a drawn band spans, about 95%: a band that reaches 0 is no lead

/** An evaluation's figures, fetched once per name. */
export function useEvaluation(name: string): { data: Evaluation | null; error: string | null } {
  const [data, setData] = React.useState<Evaluation | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    let stopped = false;
    getEvaluation(name).then(
      next => { if (!stopped) { setData(next); setError(null); } },
      reason => { if (!stopped) setError(reason instanceof Error ? reason.message : String(reason)); },
    );
    return () => { stopped = true; };
  }, [name]);
  return { data, error };
}

/** A side as a report names it: Miai C (261103), the style's seat and the day that model went live; Satori (261105). */
function sideName(side: EvaluationSide): string {
  return `${shortName(side)}${side.version === null ? '' : ` (${side.version})`}`;
}

/** An evaluation's name as the page shows it, its left side first: Miai C vs Miai A, Miai C vs Gen 399. The page makes
 *  it from the sides it shows, in either order, so it always reads as their heads do. */
export function evaluationName(data: Evaluation): string {
  return `${shortName(data.sides[0])} vs ${shortName(data.sides[1])}`;
}

/** The same without the day: what tells two sides apart when both are Miai. */
export function shortName(side: EvaluationSide): string {
  return `${side.name}${side.style === null ? '' : ` ${SEATS[side.style]}`}`;
}

function figure(value: number | null, kind: Kind): string {
  if (value === null) return '—';
  if (kind === 'rate') return fmtPct(value, value < 0.01 ? 2 : 1);
  if (kind === 'points') return fmtInt(Math.round(value));
  return fmtNumber(value, kind === 'place' ? 3 : 2);
}

/** A standard error, in the row's unit and as finely as its figure. A figure never seen has none to show. */
function margin(value: number | null, error: number | null, kind: Kind): string {
  if (value === null || !error) return '';
  const [scaled, digits] = kind === 'rate' ? [error * 100, value < 0.01 ? 2 : 1] : kind === 'points' ? [error, 0] : [error, kind === 'place' ? 3 : 2];
  // An error that rounds to nothing would read as an exact figure: it takes one more decimal.
  const shown = Number(scaled.toFixed(digits)) === 0 ? digits + 1 : digits;
  return shown === 0 ? fmtInt(Math.round(scaled)) : fmtNumber(scaled, shown);
}

function band(error: number | null): number | null {
  return error === null ? null : error * BAND_SEMS;
}

/** Whether a figure reads as zero where the page writes it. */
function readsZero(value: number | null, kind: Kind): boolean {
  return value === null || Number(figure(value, kind).replace(/[^\d.]/g, '')) === 0;
}

export function mirrored(rows: EvaluationRow[]): MirrorRow[] {
  return rows.map(row => {
    // Two figures that both read zero draw no bar: a band around nothing would be the largest thing in the panel.
    const blank = readsZero(row.left, row.kind) && readsZero(row.right, row.kind);
    return {
    label: row.label,
    left: blank ? null : row.left,
    right: blank ? null : row.right,
    leftError: blank ? null : band(row.left_error),
    rightError: blank ? null : band(row.right_error),
    leftText: figure(row.left, row.kind),
    rightText: figure(row.right, row.kind),
    leftErrorText: margin(row.left, row.left_error, row.kind),
    rightErrorText: margin(row.right, row.right_error, row.kind),
    };
  });
}

/** The two sides, the edge between them and their mean places. */
export function EvaluationHead(props: { data: Evaluation }): JSX.Element {
  const { data } = props;
  const [first, second] = data.sides;
  const names = { leftName: shortName(first), rightName: shortName(second) };
  return (
    <section className="dash-mirror-head" aria-label="The two sides">
      {data.sides.map((side, index) => {
        const lone = data.lone[index];
        const swatch = <span className="dash-legend-swatch" style={{ background: index === 0 ? 'var(--chart-miai)' : 'var(--chart-player)' }} />;
        return (
          <React.Fragment key={side.key}>
            {index === 1 && (
              <div className="dash-mirror-middle">
                <div className="dash-mirror-note">{shortName(first)}'s edge</div>
                <div className="dash-mirror-figure">{fmtSigned(data.edge.mean, 1)} pt</div>
                <div className="dash-mirror-note">± {fmtNumber(data.edge.sem, 1)} pt</div>
              </div>
            )}
            <div className={index === 0 ? 'dash-mirror-side' : 'dash-mirror-side dash-mirror-side-right'}>
              <div className="dash-mirror-name">{index === 0 && swatch}{sideName(side)}{index === 1 && swatch}</div>
              <div className="dash-mirror-figure">{fmtSigned(lone.mean, 1)} pt</div>
              <div className="dash-mirror-note">± {fmtNumber(lone.sem, 1)} pt</div>
              <div className="dash-mirror-note">1v3 against {shortName(data.sides[1 - index])}</div>
            </div>
          </React.Fragment>
        );
      })}
      <LeadBar lead={data.edge.mean} error={band(data.edge.sem)} scale={LEAD_SCALE} unit="pt" leftName={shortName(first)} rightName={shortName(second)} />
      <MirrorRows {...names} rows={mirrored([data.mean_place])} />
    </section>
  );
}
