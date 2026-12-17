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
import { ActionWithError, ServerError, useErrorText, useStrings } from '@miai/ui';
import { dispatchToTenhou, getDispatch } from '../api';
import type { DispatchSpeed } from '../api';
import { FIELD_CONSTRAINTS, type Dispatch, type DispatchRequest } from '../generated/contract';
import { useHumanCheck } from '../humanCheck';
import { strings } from '../i18n';
import type { RiichiStrings } from '../i18n';
import { playMemory } from '../board/playMemory';

const ROOM = new RegExp(FIELD_CONSTRAINTS.DispatchRequest.room.pattern);
/** How often a dispatch in progress is asked after. */
const POLL_MS = 2000;
const COUNTS = [1, 2, 3] as const;
const SPEEDS: readonly DispatchSpeed[] = ['fast', 'normal', 'slow'];

interface TenhouDispatchProps extends Pick<DispatchRequest, 'players' | 'style'> {
  /** The Play tab's length and opponents, which the dispatch plays too: East only or a hanchan; a single hand, which
   *  Tenhou has no room for, is null and sends nothing. */
  east: boolean | null;
}

/** What went wrong, kept as data so its words follow the language picker: a request that failed, or a dispatch that
 *  ended without a game. */
type Failure = { error: unknown } | { ended: 'unfilled' | 'failed' };

/** The Play tab's last block: Miai sent into a Tenhou private room, to play there as NoName at the speed chosen here.
 *  The block keeps its shape through a dispatch, and plays the length and opponents chosen above; only its button's
 *  words change, and a dispatch that has ended leaves the block ready for the next. */
export default function TenhouDispatch(props: TenhouDispatchProps): JSX.Element {
  const t = useStrings(strings);
  const errorText = useErrorText();
  const human = useHumanCheck();
  const countLabel = React.useId();
  const speedLabel = React.useId();
  // A dispatch accepted before this page opened is followed on: its state is asked for at once.
  const [kept] = React.useState(() => playMemory.dispatch());
  const [room, setRoom] = React.useState(kept?.request.room ?? '');
  const [counts, setCounts] = React.useState({ 3: 2, 4: 3 });
  const [speed, setSpeed] = React.useState<DispatchSpeed>(kept?.request.speed ?? 'slow');
  const [requested, setRequested] = React.useState<DispatchRequest | null>(kept?.request ?? null);
  const [dispatch, setDispatch] = React.useState<Dispatch | null>(kept === null ? null : { id: kept.id, state: 'joining' });
  const [failure, setFailure] = React.useState<Failure | null>(null);
  const [now, setNow] = React.useState(() => Date.now());

  const active = dispatch !== null && (dispatch.state === 'joining' || dispatch.state === 'waiting' || dispatch.state === 'playing');

  // The home switch edits the next table. Keep showing the dispatch that is actually in flight.
  const players = requested?.players ?? props.players;
  const count = requested?.count ?? counts[players];
  const east = requested?.east ?? props.east;
  const locked = requested !== null;

  // Both the initial response and a later poll can already be terminal.
  function receive(next: Dispatch): void {
    setDispatch(next);
    if (next.state === 'unfilled' || next.state === 'failed') setFailure({ ended: next.state });
    if (next.state === 'finished' || next.state === 'unfilled' || next.state === 'failed') {
      playMemory.keepDispatch(null);
      setRequested(null);
    }
  }

  React.useEffect(() => {
    if (!active) return undefined;
    const id = dispatch.id;
    // An answer that comes after this dispatch has stopped being followed changes nothing: the next one may be on its way.
    let followed = true;
    const ask = (): void => {
      getDispatch(id).then(next => {
        if (!followed) return;
        receive(next);
      }).catch(e => {
        // Only the server saying there is no such dispatch ends it here: anything else (no answer, a server
        // between two processes) is asked again, since the game goes on whatever this page can read.
        if (!followed || !(e instanceof ServerError) || e.status !== 404) return;
        playMemory.keepDispatch(null);
        setDispatch(null);
        setRequested(null);
        setFailure({ error: e });
      });
    };
    ask();
    const timer = window.setInterval(ask, POLL_MS);
    return () => {
      followed = false;
      window.clearInterval(timer);
    };
  }, [active, dispatch?.id]);

  React.useEffect(() => {
    if (dispatch?.state !== 'waiting') return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [dispatch?.state]);

  async function onSend(): Promise<void> {
    if (east === null) return;
    const request = { players, room, east, count, style: props.style, speed };
    setRequested(request);
    setDispatch(null);
    setFailure(null);
    try {
      const sent = await dispatchToTenhou(request, human.headers);
      playMemory.keepDispatch({ id: sent.id, request });
      receive(sent);
      setNow(Date.now());
    } catch (e) {
      setRequested(null);
      setFailure({ error: e });
    }
  }

  function label(): string {
    if (locked && dispatch === null) return t.dispatchJoining;
    switch (dispatch?.state) {
      case 'joining': return t.dispatchJoining;
      case 'waiting': return t.dispatchWaiting(Math.max(0, Math.ceil((dispatch.leaves_at - now) / 1000)));
      case 'playing': return t.dispatchPlaying;
      default: return t.dispatchStart;
    }
  }

  const error = failure === null ? null
    : 'error' in failure ? errorText(failure.error)
    : failure.ended === 'unfilled' ? t.dispatchUnfilled : t.dispatchFailed;

  return (
    <>
      <hr className="home-block-divider" />
      <div className="home-block">
        <h2 className="home-block-title">{t.dispatchTitle}</h2>
        <label className="field">
          <span>{t.dispatchRoom}</span>
          <input type="text" inputMode="numeric" value={room} maxLength={4} placeholder="1234" spellCheck={false} disabled={locked}
            onChange={e => setRoom(e.target.value.replace(/\D/g, ''))} />
        </label>
        <div className="field">
          <span id={countLabel}>{t.dispatchCount}</span>
          <div className="choices" role="group" aria-labelledby={countLabel}>
            {COUNTS.slice(0, players - 1).map(n => (
              <button type="button" key={n} aria-pressed={count === n} disabled={locked} onClick={() => setCounts({ ...counts, [players]: n })}>{n}</button>
            ))}
          </div>
        </div>
        <div className="field">
          <span id={speedLabel}>{t.dispatchSpeed}</span>
          <div className="choices" role="group" aria-labelledby={speedLabel}>
            {SPEEDS.map(s => (
              <button type="button" key={s} aria-pressed={speed === s} disabled={locked} onClick={() => setSpeed(s)}>{speedName(t, s)}</button>
            ))}
          </div>
          <p className="home-block-hint">{east === null ? t.dispatchNoSingle : t.dispatchRules(players, east)}</p>
        </div>
        <div className="link-anchor">
          <ActionWithError error={error}>
            <button type="button" className="primary-button" disabled={locked || human.services?.tenhou_dispatch === false || east === null || !ROOM.test(room)}
              onClick={onSend}>
              {label()}
            </button>
          </ActionWithError>
          {human.slot}
        </div>
      </div>
    </>
  );
}

/** A speed's name in the player's language. */
function speedName(t: RiichiStrings, speed: DispatchSpeed): string {
  return { fast: t.dispatchFast, normal: t.dispatchNormal, slow: t.dispatchSlow }[speed];
}
