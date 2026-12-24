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
/** The rows of each analysis panel: beside the table the attack's best and every tile the hand can hold, under a phone's
 *  Miai's choice and the played one. */
export const ATTACK_ROWS = 8;
export const DEFENCE_ROWS = 14;
export const PORTRAIT_ROWS = 2;

/** A phone's canvases, 656 wide (styles.css: `.portrait`). The review room and the editor are one height, the table over six
 *  lines of 64 px, as wide as the window where it is 390 by 694 or taller for its width. The live table is as tall as the
 *  window, and no less than its head, the table and one line of switches. */
export const REVIEW_PORTRAIT = { height: 1170 };
export const LIVE_PORTRAIT = { minHeight: 861, step: 1 };
