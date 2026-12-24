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
import { Unavailable, useStrings } from '@miai/ui';
import { strings } from '../i18n';

// FluffyStuff/riichi-mahjong-tiles glyphs (CC0), one file per MJAI tile name; see tiles/README.md.
const files = import.meta.glob('./tiles/*.svg', { eager: true, query: '?url', import: 'default' }) as Record<string, string>;
const FACES: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(files).map(([path, url]) => [path.slice('./tiles/'.length, -'.svg'.length), url]),
);

// The faces fetched and decoded at start-up, kept for the page's life so the browser keeps them too.
const kept: HTMLImageElement[] = [];
let facesReady: Promise<void> | null = null;

/** Fetches and decodes every face once, at start-up; resolves when all are drawable. A face that fails to load
 *  does not hold the page: it is drawn when it arrives, as any image. */
export function preloadTiles(): Promise<void> {
  if (facesReady === null) {
    facesReady = Promise.all(Object.values(FACES).map(url => {
      const image = new Image();
      image.decoding = 'async';
      image.src = url;
      kept.push(image);
      return image.decode().catch(() => undefined);
    })).then(() => undefined);
  }
  return facesReady;
}

/** Whether every face is fetched and decoded; turns true once and stays. */
export function useTilesReady(): boolean {
  const [ready, setReady] = React.useState(false);
  React.useEffect(() => {
    let live = true;
    void preloadTiles().then(() => { if (live) setReady(true); });
    return () => { live = false; };
  }, []);
  return ready;
}

/** Every face drawn once where nobody sees it, so each stays decoded and the table never waits on one. */
export function TileShelf(): JSX.Element {
  return (
    <div className="tile-shelf" aria-hidden="true">
      {Object.values(FACES).map(url => <img key={url} src={url} alt="" />)}
    </div>
  );
}

export type TileSize = 'held' | 'hd' | 'tb' | 'cm' | 'sm';

interface TileProps {
  /** MJAI tile name; omitted for a face-down tile; empty for a tile still to be chosen (the editor's), drawn as a
   *  face with a question mark. */
  name?: string;
  size: TileSize;
  side?: boolean;
  /** Extra classes: tsumogiri, dim, latest, pick. */
  cls?: string;
  /** Each model's probability for this choice. */
  bars?: Bar[];
}

/** One model's odds on a move, and whether it is the model shown. */
export interface Bar {
  p: number;
  current: boolean;
}

/** Every model's odds on a move as bars rising from its foot side by side, in list order: the model shown takes two
 *  thirds of the width in its fill's colour, the others share the last third. Under the face, as the fill is. */
export function ModelBars(props: { bars: Bar[] }): JSX.Element {
  return (
    <span className="model-bars" aria-hidden="true">
      {props.bars.map((bar, i) => <i key={i} className={bar.current ? 'current' : undefined} style={{ height: `${100 * bar.p}%` }} />)}
    </span>
  );
}

/** One tile: our own white face with the glyph only, or a wood back. A face is named in the page's language for
 *  screen readers; no hover text, since the face shows what it is. */
export function Tile(props: TileProps): JSX.Element {
  const t = useStrings(strings);
  const classes = ['t', props.size, props.side ? 'side' : '', props.name ? '' : 'back', props.cls ?? ''].filter(Boolean).join(' ');
  if (props.name === '') {
    return <span className={classes.replace(' back', ' unchosen')} role="img" aria-label={t.tileUnchosen}><span className="q">?</span></span>;
  }
  if (!props.name) return <span className={classes} aria-hidden="true" />;
  const face = FACES[props.name];
  // A name we have no face for is shown unavailable in the tile's own box, and reported.
  if (face === undefined) {
    return <span className={classes}><Unavailable reason={`No tile face for ${props.name}`} /></span>;
  }
  return (
    <span className={classes} role="img" aria-label={t.tileName(props.name)}>
      {props.bars !== undefined && <ModelBars bars={props.bars} />}
      <img src={face} alt="" draggable={false} />
    </span>
  );
}
