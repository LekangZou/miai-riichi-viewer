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
import { useStrings } from './language';
import { describeError, reportProblem } from './problems';
import { chromeStrings } from './strings';

/** A value the page did not expect, shown as unavailable in its own place and reported once: the one way to show it.
 * Nothing is invented in its stead; the caller's wrapper keeps the box the value would have filled. */
export function Unavailable(props: { reason: string }): JSX.Element {
  React.useEffect(() => { reportProblem('unavailable', props.reason); }, [props.reason]);
  return <span className="unavailable">—</span>;
}

function PanelFailure(): JSX.Element {
  const t = useStrings(chromeStrings);
  return <div className="panel-unavailable" role="alert">{t.panelUnavailable}</div>;
}

/** One panel's render failure, contained in the panel's own place and reported, while the rest of the page runs on.
 * `shows` names what the panel shows (a frame, a position): when it changes, a failure is cleared and the panel draws
 * again, so one bad position never hides the panel for the next. */
export class PanelBoundary extends React.Component<{ name: string; shows: string | number; children: React.ReactNode },
  { failed: boolean; shows: string | number }> {
  state = { failed: false, shows: this.props.shows };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  static getDerivedStateFromProps(props: { shows: string | number }, state: { failed: boolean; shows: string | number }):
    { failed: boolean; shows: string | number } | null {
    return props.shows === state.shows ? null : { failed: false, shows: props.shows };
  }

  componentDidCatch(error: unknown, info: React.ErrorInfo): void {
    reportProblem('render', `${this.props.name}: ${describeError(error)}`, error, info.componentStack ?? '');
  }

  render(): React.ReactNode {
    return this.state.failed ? <PanelFailure /> : this.props.children;
  }
}
