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
import { CloseButton, useStrings } from '@miai/ui';
import { actionOf } from './DecisionCard';
import { MiniMeld } from '../board/Board';
import { ATTACK_FULL, barHeight, DEFENCE_FULL, dealIn, mergedOptions, tierSums } from './analysis';
import type { AnalysisRow } from './analysis';
import { strings } from '../i18n';
import { percent } from '../board/percent';
import { tilesAtStep } from '../board/replay';
import type { Replay } from '../board/replay';
import { policyOnly } from './review';
import type { Review, ReviewDecision } from './review';
import { Tile } from '../board/Tile';

function Move(props: { row: AnalysisRow }): JSX.Element {
  const t = useStrings(strings);
  const { row } = props;
  if (row.pai) return <Tile name={row.pai} size="tb" />;
  const action = actionOf(t, row.option!);
  if (action.tiles.length === 4) return <span className="od-head"><span>{action.verb}</span><Tile name={action.called} size="cm" /></span>;
  if (action.tiles.length > 1) return <span className="od-head called"><MiniMeld option={row.option!} /><span>{action.verb}</span></span>;
  return <span className="od-head"><span>{action.verb}</span></span>;
}

function Bars(props: { values: number[] | null; full: number; good: boolean; label: string }): JSX.Element {
  const { values, full, good, label } = props;
  if (values === null) return <td className={`od ${good ? 'good' : 'bad'}`}><div className="od-hist" /></td>;
  return (
    <td className={`od ${good ? 'good' : 'bad'}`}>
      <div className="od-hist" role="img" aria-label={`${label} ${percent(values.reduce((a, b) => a + b, 0))}`}>
        {values.map((value, tier) => <span key={tier}><i className={tier >= 3 ? 'big' : ''} style={{ height: `${barHeight(value, full)}%` }} /></span>)}
      </div>
    </td>
  );
}

/** The seat's turns in a hand against Miai's: for each decision, either side's move with its chance of winning and of
 *  dealing in by point tier, the scales the side panels use. The scoreboard's window: a row opens its step and closes
 *  the window, as a row there opens a hand. */
export function TurnsWindow(props: {
  external: boolean; review: Review; view: Replay; byStep: ReadonlyMap<number, ReviewDecision>; hand: number; title: string; step: number;
  onGo: (step: number) => void; onClose: () => void;
}): JSX.Element {
  const t = useStrings(strings);
  const { review, view, byStep, hand, step } = props;
  const rows = [...byStep.entries()].filter(([at, decision]) => view.steps[at].hand === hand && decision.options.length > 1)
    .sort(([a], [b]) => a - b);
  const current = [...rows].reverse().find(([at]) => at <= step)?.[0];
  const body = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => { body.current?.querySelector('tr.on')?.scrollIntoView({ block: 'nearest' }); }, [current]);
  const firstEvent = view.steps[view.hands[hand].start].at;
  const turnOf = (at: number) => Math.max(1, review.events.slice(firstEvent, at + 1).filter(e => e.type === 'tsumo' && e.actor === review.seat).length);
  const policy = policyOnly(review);
  const metrics = (row: AnalysisRow, tiles: ReturnType<typeof tilesAtStep>) => policy
    ? <td className="num">{row.p === 0 ? '0%' : percent(row.p)}</td>
    : <>
      <Bars values={tierSums(row.groups)} full={ATTACK_FULL} good label={t.colWin} />
      <Bars values={dealIn(row, tiles)} full={DEFENCE_FULL} good={false} label={t.colDeal} />
    </>;
  const heads = policy ? <th>{t.colPolicy}</th> : <><th>{t.colWin}</th><th>{t.colDeal}</th></>;
  const columns = (
    <colgroup>
      <col className="turn-no" /><col className="turn-move" /><col />{!policy && <col />}<col className="turn-move" /><col />{!policy && <col />}
    </colgroup>
  );
  return (
    <div className="popout scoreboard turns" role="dialog" aria-label={t.turns}>
      <div className="scoreboard-header">
        <h3>{props.title} · {t.turns}</h3>
        <div className="scoreboard-header-right"><CloseButton label={t.closeTurns} onClick={props.onClose} /></div>
      </div>
      <div className="scoreboard-tables">
        <div className="scoreboard-head-wrap">
          <table className="scoreboard-table sum turns-table">
            {columns}
            <thead><tr>
              <th>{t.colTurn}</th><th>{props.external ? t.colPick : 'Miai'}</th>{heads}<th>{t.colPlayed}</th>{heads}
            </tr></thead>
          </table>
        </div>
        <div className="scoreboard-body-wrap" ref={body}>
          <table className="scoreboard-table sum turns-table">
            {columns}
            <tbody>
              {rows.map(([at, decision]) => {
                const options = mergedOptions(decision);
                const pick = options.find(option => option.pick)!;
                const played = options.find(option => option.played) ?? null;
                const tiles = tilesAtStep(review.tiles, view, at);
                return (
                  <tr key={at} className={`open ${decision.bad ? 'bad' : decision.matched === false ? 'differs' : ''} ${at === current ? 'on' : ''}`} onClick={() => props.onGo(at)}>
                    <td className="num"><button type="button" className="row-open">{turnOf(view.steps[at].at)}</button></td>
                    <td className="turn-move"><Move row={pick} /></td>
                    {metrics(pick, tiles)}
                    {played === null ? <td colSpan={policy ? 2 : 3} /> : <>
                      <td className="turn-move"><Move row={played} /></td>
                      {metrics(played, tiles)}
                    </>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
