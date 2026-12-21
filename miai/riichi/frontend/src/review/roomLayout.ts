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
export const ATTACK_ROWS = 8;
export const DEFENCE_ROWS = 14;
const MIN_ROWS = 3;
const TABLE = 688;
const EDGES = 8 * 2;
const LINE = 45;
const NAV = 4 * LINE + 8; // four button lines, padding and rule
// Under a portrait table the panels stand against it and against each other, a column a box, ruled where two meet.
// Both columns keep one grid of lines from the table down, so their rules meet across the rule between them: the card
// is two lines with the rule under it, the attack panel a whole count of lines and the 6px it keeps under its last
// row's rule, as on the desktop, the controls last.
const BELOW_TABLE = EDGES + TABLE;
const RULE = 1;
const FOOT = NAV + RULE; // the controls and the column's own edge
const PORTRAIT_CARD = 2 * LINE - RULE;
const ATTACK_FOOT = 6;
const attackLines = (height: number) => Math.floor((height - BELOW_TABLE - ATTACK_FOOT - FOOT) / LINE);

export const REVIEW_PORTRAIT = { minHeight: BELOW_TABLE + (MIN_ROWS + 1) * LINE + ATTACK_FOOT + FOOT, step: LINE };
export const portraitReviewTracks = (height: number) => `${TABLE}px ${PORTRAIT_CARD}px ${attackLines(height) * LINE + ATTACK_FOOT - PORTRAIT_CARD}px ${FOOT}px`;

// A portrait editor's two columns are each ruled in three: a line (the status, the tabs' switch); the open tab's half,
// six of the palette's ten lines on the left and four on the right; then two lines of declarations on the left and
// the controls' four on the right. Nine lines each. The column is as tall as the review's own tracks under the table
// for five lines, so the analysis of a position keeps the controls where the editor has them.
export const PALETTE_LINES = 10;
export const PALETTE_SPLIT = 6;
const COLUMN = (1 + PALETTE_LINES - PALETTE_SPLIT) * LINE + ATTACK_FOOT + FOOT; // the first line holds its own rule; 3 over the palette's first line and under its last
export const EDITOR_PORTRAIT = { height: BELOW_TABLE + COLUMN };
export const portraitEditorTracks = `${TABLE}px ${COLUMN}px`;

export function roomRows(layout: { height: number; portrait: boolean }) {
  if (!layout.portrait) return { attack: ATTACK_ROWS, defence: DEFENCE_ROWS };
  const lines = attackLines(layout.height);
  // The first line is the panel head. The defence panel stands under the card, beside the controls too, less the rule over it and its own edge.
  return { attack: lines - 1, defence: Math.floor((lines * LINE + ATTACK_FOOT + FOOT - PORTRAIT_CARD - 2 * RULE) / LINE) - 1 };
}
