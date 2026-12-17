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
import { MIAI_COLOR, PLAYER_COLOR } from './colors';
import { fmtNumber, leadBarReading, mirrorBand, mirrorWidths, type MirrorRow } from './figures';

const MIRROR_LEFT_BAND = 'var(--live-fill)';
const MIRROR_RIGHT_BAND = 'var(--done-bg)';

/** Who leads and by how much: one bar from the middle towards the leader's side, against a fixed scale either way, with a
 * rule at the lead itself. A band that reaches past the middle goes on in the other track, which is the lead in doubt. */
export function LeadBar(props: {
  lead: number | null;
  error: number | null;
  scale: number;
  unit: string;
  leftName: string;
  rightName: string;
}): JSX.Element {
  const { lead, left, end, error } = leadBarReading(props.lead, props.error, props.scale);
  const color = left ? MIAI_COLOR : PLAYER_COLOR;
  const bandColor = left ? MIRROR_LEFT_BAND : MIRROR_RIGHT_BAND;
  const ahead = (
    <>
      <span className="dash-mirror-fill" style={{ width: `${end}%`, background: color }} />
      <span className="dash-mirror-band" style={mirrorBand(end, error, left, bandColor)} />
      <span className="dash-mirror-mean" style={{ [left ? 'right' : 'left']: `${end}%`, background: color }} />
    </>
  );
  const behind = error > end ? <span className="dash-mirror-band" style={mirrorBand(-end, error, !left, bandColor)} /> : null;
  const leader = left ? props.leftName : props.rightName;
  return (
    <div className="dash-mirror-lead-bar" role="img" aria-label={`${leader} ahead by ${fmtNumber(Math.abs(lead), 1)} ${props.unit}, on a scale of ${props.scale} ${props.unit} either way`}>
      <div className="dash-mirror-bars">
        <span className="dash-mirror-track dash-mirror-track-left">{lead !== 0 && (left ? ahead : behind)}</span>
        <span className="dash-mirror-track">{lead !== 0 && (left ? behind : ahead)}</span>
      </div>
      <div className="dash-mirror-scale" aria-hidden="true">
        <span>{props.scale} {props.unit}</span><span>0</span><span>{props.scale} {props.unit}</span>
      </div>
    </div>
  );
}

/** Two sides' figures read from the middle out, the first on the left: a label between the values, two bars meeting
 * under it. Each bar holds its side's share of the row, and a pale band the row's error either side of its end shows how
 * far that end could move, the band of a curve on a bar. */
export function MirrorRows(props: { rows: MirrorRow[]; leftName: string; rightName: string }): JSX.Element {
  return (
    <ul className="dash-mirror">
      {props.rows.map(row => {
        const widths = mirrorWidths(row);
        const leftBand = widths.leftError === null ? null : mirrorBand(widths.left, widths.leftError, true, MIRROR_LEFT_BAND);
        const rightBand = widths.rightError === null ? null : mirrorBand(widths.right, widths.rightError, false, MIRROR_RIGHT_BAND);
        return (
          <li
            key={row.label}
            className="dash-mirror-row"
            aria-label={`${row.label}: ${props.leftName} ${row.leftText}${row.leftErrorText && ` ± ${row.leftErrorText}`}, ${props.rightName} ${row.rightText}${row.rightErrorText && ` ± ${row.rightErrorText}`}`}
          >
            <div className="dash-mirror-line">
              <span>
                <span>{row.leftText}</span>
                {row.leftErrorText && <> <span className="dash-mirror-error">± {row.leftErrorText}</span></>}
              </span>
              <span className="dash-mirror-label">{row.label}</span>
              <span>
                <span>{row.rightText}</span>
                {row.rightErrorText && <> <span className="dash-mirror-error">± {row.rightErrorText}</span></>}
              </span>
            </div>
            <div className="dash-mirror-bars" aria-hidden="true">
              <span className="dash-mirror-track dash-mirror-track-left">
                <span className="dash-mirror-fill" style={{ width: `${widths.left}%`, background: MIAI_COLOR }} />
                {leftBand && <span className="dash-mirror-band" style={leftBand} />}
              </span>
              <span className="dash-mirror-track">
                <span className="dash-mirror-fill" style={{ width: `${widths.right}%`, background: PLAYER_COLOR }} />
                {rightBand && <span className="dash-mirror-band" style={rightBand} />}
              </span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
