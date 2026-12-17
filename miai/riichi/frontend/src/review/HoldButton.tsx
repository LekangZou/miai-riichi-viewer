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

const HOLD_MS = 600;

/** Branches and new analyses share one gesture. A secondary click is meaningful only for branches. */
export function HoldButton({ onHold, onSecondary, children, className, disabled, ...props }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { onHold: () => void; onSecondary: (() => void) | null }): JSX.Element {
  const [holding, setHolding] = React.useState(false);
  const timer = React.useRef<number | null>(null);
  const fire = React.useRef({ onHold, onSecondary });
  fire.current = { onHold, onSecondary };
  const stop = () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    setHolding(false);
  };
  const start = (action: 'onHold' | 'onSecondary') => {
    if (disabled || timer.current !== null) return;
    setHolding(true);
    timer.current = window.setTimeout(() => { stop(); fire.current[action]?.(); }, HOLD_MS);
  };
  React.useEffect(() => { if (disabled) stop(); }, [disabled]);
  React.useEffect(() => stop, []);
  return (
    <button {...props} type="button" className={[className, 'hold-btn', holding && 'holding'].filter(Boolean).join(' ')} disabled={disabled}
      style={{ '--hold-ms': `${HOLD_MS}ms` } as React.CSSProperties}
      onPointerDown={e => {
        if (e.button !== 0 && !(e.button === 2 && onSecondary)) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        start(e.button === 0 ? 'onHold' : 'onSecondary');
      }}
      onPointerUp={stop} onPointerCancel={stop} onLostPointerCapture={stop} onBlur={stop}
      onContextMenu={e => e.preventDefault()}
      onKeyDown={e => { if ((e.key === 'Enter' || e.key === ' ') && !e.repeat) { e.preventDefault(); start('onHold'); } }}
      onKeyUp={e => { if (e.key === 'Enter' || e.key === ' ') stop(); }}>
      {children}
    </button>
  );
}
