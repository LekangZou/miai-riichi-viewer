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
import { MiniMeld } from '../board/Board';
import { HeldTile, useHeldTile } from '../board/heldTile';
import { Tile } from '../board/Tile';
import { kindOf } from '../board/tiles';
import { placeOf } from '../board/seats';
import { NEXT_AT, addAddedKan, addClosedKan, addKita, forcedCut, left, pickConflict, rulesOf, sameCall, seatLines, setCall, setDeclaration, setRiichiNext, viewOf, wayCount } from './editor';
import type { Call, DeclKind, Discard, Position, Target } from './editor';

/** The desktop's palette, ten lines of four columns read down: each suit 1 to 9 with the red five after its fives, and
 *  the honours. */
const PALETTE_ROWS: (string | null)[][] = Array.from({ length: 10 }, (_, row) => {
  const n = ['1', '2', '3', '4', '5', '5r', '6', '7', '8', '9'][row];
  const suits = ['m', 'p', 's'].map(suit => (n === '5r' ? `5${suit}r` : `${n}${suit}`));
  return [...suits, ['E', 'S', 'W', 'N', 'P', 'F', 'C'][row] ?? null];
});

/** The portrait editor's, a keypad: each suit three by three, then the red fives, the dragons and, the one line of
 *  four, the winds last. */
const square = (suit: string) => [0, 3, 6].map(from => [1, 2, 3].map(n => `${from + n}${suit}`));
const beside = (left: string[][], right: string[][]) => left.map((row, i) => [...row, ...right[i]]);
const PAD_ROWS: string[][] = [
  ...beside(square('m'), square('p')),
  ...beside(square('s'), [['5mr', '5pr', '5sr'], ['P', 'F', 'C'], ['E', 'S', 'W', 'N']]),
];

export interface Choice { by: number; kind: DeclKind }

type Edit = (p: Position, focus: Target | null, options?: { notice: string | null }) => void;
type RelName = (seat: number) => string;
export interface PaletteProps {
  p: Position; focus: Target; place: Target; seats: ReturnType<typeof seatLines>; edit: Edit;
  cutNext: boolean; cutAt: (at: number) => void;
  counts: Map<string, number>; pickAll: (tiles: string[], drawnCut: boolean) => void;
  deletable: boolean; del: () => void;
  undo: (() => void) | null; redo: (() => void) | null;
  clearHand: (() => void) | null; clearPlay: (() => void) | null;
  choosing: Choice | null; setChoosing: (choice: Choice | null) => void; cutBy: (k: number) => string | null; relName: RelName;
}

function PaletteKey(props: { label: string; run: (() => void) | null; on?: boolean; shortcut?: string; title?: string }): JSX.Element {
  return <button type="button" className="action-btn" aria-pressed={props.on} aria-keyshortcuts={props.shortcut} title={props.title}
    disabled={props.run === null} onClick={props.run ?? undefined}>{props.label}</button>;
}

/** The palette's first line of keys: back and on through the edits, and the two that clear a whole part. */
export function PaletteEdits({ undo, redo, clearHand, clearPlay }: PaletteProps): JSX.Element {
  const t = useStrings(strings);
  return (
    <div className="palette-row">
      <PaletteKey label={t.editUndo} shortcut="Control+Z" run={undo} />
      <PaletteKey label={t.editRedo} shortcut="Control+Shift+Z" run={redo} />
      <PaletteKey label={t.editClearHand} run={clearHand} />
      <PaletteKey label={t.editClearRiver} run={clearPlay} />
    </div>
  );
}

/** What is done to the framed tile: deleted, or as a discard, the framed one or the next, its two switches. One seat at
 *  most may declare riichi at a moment, so that switch names none. */
function TileKeys({ p, focus, seats, edit, cutNext, cutAt, deletable, del }: PaletteProps): JSX.Element {
  const t = useStrings(strings);
  const atNext = focus.kind === 'next';
  const framed = focus.kind === 'step' ? viewOf(p).play[focus.k] : undefined;
  const cutIndex = atNext ? viewOf(p).play.length : focus.kind === 'step' && framed?.kind === 'discard' ? focus.k : null;
  const forced = cutIndex === null ? null : forcedCut(p, cutIndex);
  const cutOn = atNext ? forced ?? cutNext : framed?.kind === 'discard' && framed.tsumogiri;
  const cutLocked = cutIndex === null || (forced !== null && forced === cutOn);
  const { riichi } = seats.lines[framed?.kind === 'discard' ? framed.seat : seats.actor];
  const toggleRiichi = () => {
    if (atNext) edit(setRiichiNext(p, !viewOf(p).riichiNext), focus);
    else if (focus.kind === 'step') edit(setDeclaration(p, focus.k, !riichi.on), focus);
  };
  return (
    <>
      <PaletteKey label={t.editRemove} shortcut="Delete Backspace" run={deletable ? del : null} />
      <PaletteKey label={t.editToggleRiichi} on={riichi.on} run={riichi.on || riichi.allowed ? toggleRiichi : null} />
      <PaletteKey label={t.editToggleTsumogiri} on={cutOn} run={cutLocked ? null : () => cutAt(atNext ? NEXT_AT : cutIndex!)} />
    </>
  );
}

/** What the frame takes: a tile picked, from the hand or as the drawn one's cut, or neither. */
function usePicks({ p, focus, place, counts, cutNext }: PaletteProps) {
  const rules = rulesOf(p);
  const atNext = focus.kind === 'next';
  const framedStep = focus.kind === 'step' ? viewOf(p).play[focus.k] : undefined;
  const discardFramed = atNext || (framedStep?.kind === 'discard' && framedStep.call === null);
  return {
    exists: (pai: string) => rules.kinds.includes(kindOf(pai)) && (!pai.endsWith('r') || rules.reds.includes(pai)),
    rest: (pai: string) => Math.max(0, left(rules, counts, pai)),
    primary: (pai: string) => pickConflict(p, place, pai, atNext ? cutNext : undefined) === null,
    drawnCut: (pai: string) => discardFramed && pickConflict(p, place, pai, true) === null,
  };
}

/** The desktop's tiles, each with how many are left. What cannot go into the frame is off. */
export function PaletteTiles(props: PaletteProps): JSX.Element {
  const t = useStrings(strings);
  const { pickAll } = props;
  const picks = usePicks(props);
  const cell = (pai: string) => {
    const primary = picks.primary(pai);
    const drawnCut = picks.drawnCut(pai);
    return (
      <button type="button" key={pai} className="edit-tile palette-cell" disabled={!primary && !drawnCut} title={t.editCellHint}
        onMouseDown={e => e.preventDefault()} onClick={() => pickAll([pai], false)}
        onContextMenu={e => { e.preventDefault(); if (drawnCut) pickAll([pai], true); }}>
        <Tile name={pai} size="tb" />
        <small>×{picks.rest(pai)}</small>
      </button>
    );
  };
  return (
    <div className="palette-tiles">
      {PALETTE_ROWS.map((row, i) => row.map((pai, k) => (pai !== null && picks.exists(pai) ? cell(pai) : <span key={`${i}-${k}`} aria-hidden="true" />)))}
    </div>
  );
}

/** The portrait editor's tiles, as large as the hand's: held, slid over and let go (`useHeldTile`). */
export function PalettePad(props: PaletteProps & { onHeld: (pai: string | null) => void }): JSX.Element {
  const t = useStrings(strings);
  const picks = usePicks(props);
  const pick = (pai: string) => props.pickAll([pai], false);
  const { held, handlers } = useHeldTile(pick, props.onHeld);
  return (
    <div className="palette-pad" role="group" aria-label={t.editPalette} {...handlers}>
      {PAD_ROWS.map((row, i) => (
        <div className="pad-row" key={i}>
          {row.map(pai => {
            if (!picks.exists(pai)) return <span className="pad-tile" key={pai} aria-hidden="true" />;
            const off = !picks.primary(pai);
            // A finger's click follows its press, which has picked already; a keyboard's has none before it.
            return (
              <button type="button" key={pai} className={`pad-tile${held === pai ? ' held' : ''}`} data-pai={off ? undefined : pai} aria-disabled={off || undefined}
                onMouseDown={e => e.preventDefault()} onClick={e => { if (e.detail === 0 && !off) pick(pai); }}>
                <Tile name={pai} size="hd" cls={off ? 'dim' : ''} />
                {held === pai && <HeldTile name={pai} />}
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );
}

/** Three lines of keys: the framed tile's own and the one call a single seat may make; the pons; the kans, a column to
 *  each seat. While a call's ways are open the three lines are theirs, two to a line, each drawn whole as the meld it
 *  makes, and Cancel first: six places, and a call has five ways at most. */
export function PaletteActions(props: PaletteProps): JSX.Element {
  const t = useStrings(strings);
  const { p, seats, choosing, setChoosing, edit, cutBy, relName } = props;
  const viewer = p.seat;
  const rules = rulesOf(p);
  const { subjectK, subject, current, actor } = seats;
  const applyCall = (call: Call) => {
    if (subjectK !== null) edit(setCall(p, subjectK, sameCall(call, current) ? null : call), null, { notice: cutBy(subjectK) });
  };
  // A closed kan is a "?" kan, its kind chosen on the palette; the seat's own hand is the person's, apart from it.
  const declareClosed = () => {
    const next = addClosedKan(p);
    edit(next, { kind: 'step', k: viewOf(next).play.length - 1 });
  };
  const choose = (by: number, kind: DeclKind) => {
    const line = seats.lines[by];
    if (line.pressed[kind] && current !== null) { applyCall(current); return; }
    const w = line.ways[kind];
    if (wayCount(w) > 1) { setChoosing({ by, kind }); return; }
    if (w.open.length === 1) applyCall(w.open[0]);
    else if (w.closed) declareClosed();
    else if (w.added.length === 1) edit(addAddedKan(p, w.added[0]), null);
  };
  const kindName = { chi: t.editChi, pon: t.editPon, kan: t.editKan } as const;
  if (choosing !== null) {
    const w = seats.lines[choosing.by].ways[choosing.kind];
    const ways: React.ReactNode[] = [
      <button type="button" className="action-btn" key="cancel" aria-keyshortcuts="Escape"
        aria-label={`${t.cancel} ${t.seatAction(relName(choosing.by), kindName[choosing.kind])}`} onClick={() => setChoosing(null)}>{t.cancel}</button>,
      ...w.open.map((call, i) => (
        <button type="button" className="action-btn action-way" key={`call${i}`} aria-pressed={sameCall(call, current)} onClick={() => applyCall(call)}>
          <MiniMeld option={{ event: { type: call.kind, actor: call.by, target: subject?.seat, pai: subject?.pai,
            consumed: call.tiles.filter((_, j) => j !== call.tiles.indexOf(subject?.pai ?? '')) } }} />
        </button>)),
      ...(w.closed ? [
        <button type="button" className="action-btn action-way" key="closed" aria-label={t.editAnkan} onClick={declareClosed}>
          <MiniMeld option={{ event: { type: 'ankan', actor, consumed: ['', '', '', ''] } }} />
        </button>] : []),
      ...w.added.map(k => {
        const tiles = (viewOf(p).play[k] as Discard).call!.tiles;
        return (
          <button type="button" className="action-btn action-way" key={`added${k}`} onClick={() => edit(addAddedKan(p, k), null)}>
            <MiniMeld option={{ event: { type: 'kakan', actor, pai: kindOf(tiles[0]), consumed: tiles } }} />
          </button>);
      }),
    ];
    return (
      <div className="palette-actions">
        {[0, 1, 2].map(r => <div className="palette-row way-pair" key={r}>{ways.slice(r * 2, r * 2 + 2)}</div>)}
      </div>
    );
  }
  const callKey = (seat: number, kind: DeclKind) => {
    const line = seats.lines[seat];
    const on = line.pressed[kind];
    return <PaletteKey key={`${kind}${seat}`} label={t.seatAction(relName(seat), kindName[kind])} on={on} title={subjectK === null ? t.editNoSubject : undefined}
      run={on || wayCount(line.ways[kind]) > 0 ? () => choose(seat, kind) : null} />;
  };
  // The discard's next seat, the one that may chi it; the seat to discard next where no discard is acted on.
  const first = subject === null ? actor : (subject.seat + 1) % seats.lines.length;
  // One seat may chi or set a North aside at a moment, so either is one key, named by that seat; a three-seat table
  // has no chi, and its North takes the place.
  const oneSeat = rules.kita ? <PaletteKey label={t.seatAction(relName(actor), t.kita)} run={seats.lines[actor].kita ? () => edit(addKita(p), null) : null} />
    : rules.chi ? callKey(first, 'chi') : <span />;
  // A seat's column keeps its place at the table: at three seats the opening North's stays empty.
  const seatAt = [0, 1, 2, 3].map(place => seats.lines.findIndex((_, s) => placeOf(s, viewer) === place));
  const kindLine = (kind: 'pon' | 'kan') => (
    <div className="palette-row">{seatAt.map((seat, place) => seat < 0 ? <span key={`none${place}`} /> : callKey(seat, kind))}</div>);
  return (
    <div className="palette-actions">
      <div className="palette-row">
        <TileKeys {...props} />
        {oneSeat}
      </div>
      {kindLine('pon')}
      {kindLine('kan')}
    </div>
  );
}

/** The desktop's palette, a column: its name, the tiles, the keys. */
export function EditorPalette(props: PaletteProps): JSX.Element {
  const t = useStrings(strings);
  return (
    <aside className="side-panel palette" aria-label={t.editPalette}>
      <div className="edit-title">{t.editPositionTitle}</div>
      <PaletteTiles {...props} />
      <div className="palette-keys">
        <PaletteEdits {...props} />
        <PaletteActions {...props} />
      </div>
    </aside>
  );
}
