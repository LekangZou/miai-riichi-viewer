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

/** The two tables of a finished hand a replay can show: the player's own (`a`), and Miai's in the player's seat on the
 *  same deal (`b`). */
export type ReplayTableKey = 'a' | 'b';

/** Everything a table needs to render a replay, owned by the caller (the /replay page, or a debug page with static
 *  frames). The table itself holds no replay state: the same component renders a live room and a replayed hand. */
export interface ReplayControl<F> {
  /** The hand's number in its match, shown in the transport row. */
  handNumber: number;
  frames: F[];
  step: number;
  playing: boolean;
  table: ReplayTableKey;
  /** Which of the two tables can be selected: a bot table that is still being played out, or was never logged, is
   *  offered as a disabled button. */
  available: Record<ReplayTableKey, boolean>;
  onStep: (step: number) => void;
  onTogglePlay: () => void;
  onSelectTable: (table: ReplayTableKey) => void;
  /** State and handler for the share control in the header, which reads "Copied" for a moment after a copy. The
   *  canvas is fixed to the viewport, so page-level chrome under it would never be seen: anything the replay page
   *  needs to offer has to live in the header. */
  linkCopied: boolean;
  onShare: () => void;
}

/** What a hand record holds of its tables: each one's frames, or null for a table not recorded (yet). */
export interface RecordedHand<F> {
  tables: Record<ReplayTableKey, { frames: F[] } | null>;
}

/** A replay page's hand: its load failed, it is on its way, or it is shown at a frame of one of its tables. */
export type HandReplay<F, H> =
  | { status: 'failed'; error: unknown }
  | { status: 'loading' }
  | { status: 'ready'; hand: H; frame: F; control: ReplayControl<F> };

const REPLAY_STEP_MS = 900;
/** How often to look again while the bot table is still being played out. A hand opened the moment it ended can
 *  arrive with `tables.b === null`; without this the button would stay disabled until the reader thought to reload. */
const PENDING_TABLE_POLL_MS = 3000;
const LINK_COPIED_MS = 1600;

/**
 * A finished hand played back on its own page, addressed by its permanent id: loaded by `load` (a function made once,
 * at module scope), landing on the table it has, playing one frame per step, and polling until a bot table still
 * being played out lands. `handNumber` reads the hand's number in its match from the record.
 */
export function useHandReplay<F, H extends RecordedHand<F>>(
  handId: string,
  load: (handId: string) => Promise<H>,
  handNumber: (hand: H) => number,
): HandReplay<F, H> {
  const [hand, setHand] = React.useState<H | null>(null);
  // The failed load itself (wrapped, since the error can be any value), so its text is rendered in the current
  // language.
  const [failure, setFailure] = React.useState<{ error: unknown } | null>(null);
  const [table, setTable] = React.useState<ReplayTableKey>('a');
  const [step, setStep] = React.useState(0);
  const [playing, setPlaying] = React.useState(true);
  const [copied, setCopied] = React.useState(false);
  // Bumped when a poll for the pending bot table fails, purely to re-run the effect that schedules the next look.
  const [pollAttempt, setPollAttempt] = React.useState(0);

  React.useEffect(() => {
    let cancelled = false;
    setHand(null);
    setFailure(null);
    load(handId)
      .then(result => {
        if (cancelled) return;
        setHand(result);
        // Land on whichever table this hand actually has: a hand whose bot table is still running has no `b` yet.
        setTable(result.tables.a === null ? 'b' : 'a');
        setStep(0);
        setPlaying(true);
      })
      .catch(e => { if (!cancelled) setFailure({ error: e }); });
    return () => { cancelled = true; };
  }, [handId, load]);

  // The bot table can still be running when this page opens. Look again until it lands, so the button turns itself on
  // rather than needing a reload. Nothing else about the hand changes once it is finished, so this stops as soon as
  // both tables are present.
  //
  // Each attempt schedules the next by changing a dependency: a success replaces `hand`, a failure bumps
  // `pollAttempt`. Without the latter a single transient error would end the polling for good, since a caught
  // rejection changes nothing the effect depends on.
  const botTablePending = hand !== null && hand.tables.b === null;
  React.useEffect(() => {
    if (!botTablePending) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      load(handId)
        .then(result => { if (!cancelled) setHand(result); })
        .catch(() => { if (!cancelled) setPollAttempt(n => n + 1); });
    }, PENDING_TABLE_POLL_MS);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [botTablePending, hand, pollAttempt, handId, load]);

  const frames = hand === null ? [] : (hand.tables[table]?.frames ?? []);

  React.useEffect(() => {
    if (!playing || frames.length === 0 || step >= frames.length - 1) return;
    const timer = setTimeout(() => {
      setStep(current => {
        const next = Math.min(current + 1, frames.length - 1);
        if (next >= frames.length - 1) setPlaying(false);
        return next;
      });
    }, REPLAY_STEP_MS);
    return () => clearTimeout(timer);
  }, [playing, step, frames.length]);

  if (failure !== null) return { status: 'failed', error: failure.error };
  if (hand === null || frames.length === 0) return { status: 'loading' };

  async function copyLink(): Promise<void> {
    await navigator.clipboard.writeText(window.location.href);
    setCopied(true);
    window.setTimeout(() => setCopied(false), LINK_COPIED_MS);
  }

  const shown = Math.min(step, frames.length - 1);
  return {
    status: 'ready',
    hand,
    frame: frames[shown],
    control: {
      handNumber: handNumber(hand),
      frames,
      step: shown,
      playing,
      table,
      available: { a: hand.tables.a !== null, b: hand.tables.b !== null },
      onStep: next => { setPlaying(false); setStep(next); },
      onTogglePlay: () => {
        // Play on the last frame restarts from the deal.
        if (!playing && step >= frames.length - 1) setStep(0);
        setPlaying(value => !value);
      },
      onSelectTable: next => { setTable(next); setStep(0); setPlaying(true); },
      linkCopied: copied,
      onShare: () => { void copyLink(); },
    },
  };
}
