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
import { useStrings } from '@miai/ui';
import { strings } from '../i18n';
import type { HandSummary } from '../board/replay';
import { lossesOf, lossText, meanLossText } from './review';
import type { Review } from './review';

/* The review's last step, after NAGA's game report: the seat's agreement and bad-move rates, its own
 * record over the game, and what its moves gave up against Miai's on the game end's scale. The places are the game's own last step, before it. */

interface SeatRecord {
  wins: number;
  winPoints: number | null;
  dealIns: number;
  dealInPoints: number | null;
  riichi: number;
  calls: number;
}

/** The seat's own record over the game, from its events; a double ron counts its hand once. */
function recordOf(review: Review): SeatRecord {
  const seat = review.seat;
  const record: SeatRecord = { wins: 0, winPoints: 0, dealIns: 0, dealInPoints: 0, riichi: 0, calls: 0 };
  let dealtIn = false;
  let called = false;
  for (const e of review.events) {
    if (e.type === 'start_kyoku') {
      dealtIn = called = false;
    } else if (e.type === 'hora' && e.actor === seat) {
      record.wins += 1;
      record.winPoints = e.deltas && record.winPoints !== null ? record.winPoints + e.deltas[seat] : null;
    } else if (e.type === 'hora' && e.target === seat) {
      record.dealInPoints = e.deltas && record.dealInPoints !== null ? record.dealInPoints - e.deltas[seat] : null;
      if (!dealtIn) record.dealIns += 1;
      dealtIn = true;
    } else if (e.type === 'reach' && e.actor === seat) {
      record.riichi += 1;
    } else if (['chi', 'pon', 'daiminkan'].includes(e.type) && e.actor === seat && !called) {
      record.calls += 1;
      called = true;
    }
  }
  return record;
}

/** The score adjustment and rank bonuses must use the unit recorded by this review. */
function LossBasis(props: { placePoints: readonly number[]; pointsPerPt: number }): JSX.Element {
  const placeText = (points: number) => {
    const value = Math.round(Math.abs(points) * 100 / props.pointsPerPt) / 100;
    return `${points > 0 ? '+' : points < 0 ? '−' : ''}${value}pt`;
  };
  const t = useStrings(strings);
  const id = React.useId();
  return (
    <span className="nav-help stat-help" tabIndex={0} role="img" aria-label={t.lossBasis} aria-describedby={id}>
      ?
      <span className="nav-help-tip" role="tooltip" id={id}>
        <span className="tip-intro">{t.lossDefinition}</span>
        <span className="tip-head">{t.lossBasis}</span>
        {props.placePoints.map((points, place) => (
          <span className="nav-help-row" key={place}><b>{t.place(place + 1)}</b><span>{placeText(points)}</span></span>))}
        <span className="tip-head">{t.lossScore}</span>
        <span className="nav-help-row"><b>{t.lossScoreStep(props.pointsPerPt.toLocaleString('en-US'))}</b><span>1pt</span></span>
      </span>
    </span>
  );
}

export function ReviewReport(props: { review: Review; hands: HandSummary[] }): JSX.Element {
  const t = useStrings(strings);
  const { review, hands } = props;
  const total = review.summary;
  const record = recordOf(review);
  const losses = lossesOf(review);
  const rows: [string, string, JSX.Element?][] = [
    [t.statHands, String(hands.length)],
    [t.statWins, String(record.wins)],
    [t.statWinPoints, String(record.winPoints ?? '–')],
    [t.statDealIns, String(record.dealIns)],
    [t.statDealInPoints, String(record.dealInPoints ?? '–')],
    [t.statRiichi, String(record.riichi)],
    [t.statCalls, String(record.calls)],
    [t.statDecisions, String(total.decisions)],
  ];
  if (losses !== null) rows.unshift(
    [t.statLoss, `${meanLossText(losses.mean)}pt`, review.points_per_pt !== null ? <LossBasis placePoints={review.place_points} pointsPerPt={review.points_per_pt} /> : undefined],
    [t.statBadLoss, `${lossText(losses.bad)}pt`],
  );
  return (
    // The game end's own place, the frame the places stood in a step before.
    <div className="settle report" role="group" aria-label={t.reviewSummary}>
      <div className="settle-head"><span className="settle-word">{t.reviewSummary}</span><b>{review.names[review.seat]}</b></div>
      <div className="report-rates">
        <div><span className="lab">{t.colAgreement}</span><span className="big">{t.rate(total.agreement, total.decisions)}</span></div>
        <div><span className="lab">{t.colBadRate}</span><span className={`big ${total.bad ? 'neg' : ''}`}>{t.rate(total.bad, total.decisions)}</span></div>
      </div>
      <div className="report-stats">
        {rows.map(([label, value, help]) => (
          <div className="stat" key={label}><span className="stat-name">{label}{help}</span><span className="num">{value}</span></div>
        ))}
      </div>
    </div>
  );
}
