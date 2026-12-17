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
import type {
  LatencySnapshot,
  MeanCi,
  ModeStats_Any_,
  SeriesPoint,
  STATS_RANGES,
  STATS_VERSIONS,
  StatsPayload_Any_,
  SystemSnapshot,
} from '../generated/sharedContract.js';

/* `GET /api/stats` (miai/server/wire.py, through the generated shared contract). */

/** The ranges and the bot versions the server offers, from its own declaration. */
export type StatsRange = (typeof STATS_RANGES)[number];

/** Which bots' hands count: only those against the exact bot this server runs now, or every hand. */
export type StatsVersion = (typeof STATS_VERSIONS)[number];

export type { LatencySnapshot, MeanCi, SeriesPoint, SystemSnapshot };

/** One mode's block, with the game's own breakdown `G` (each game's generated `<Game>Game`). */
export type ModeBlock<G> = Omit<ModeStats_Any_, 'game'> & { game: G };

/** `GET /api/stats` of a game whose breakdown is `G`: each game's generated `StatsPayload_<Game>Game_` is one. */
export type StatsPayload<G> = Omit<StatsPayload_Any_, 'by_mode'> & { by_mode: Record<string, ModeBlock<G>> };

/** What the dashboard asks its game's server for: the game calls its own `GET /api/stats` route. */
export interface StatsQuery {
  range: StatsRange;
  version: StatsVersion;
}
