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
import { progressShare } from './progress';

/** A review's bar, one per phase: while it waits its turn (`waiting`) a blue bar of the expected wait still to come,
 *  running down until the review starts; while it runs, how far it has got. It keeps the clock of the first answer it
 *  gets and moves on by itself between polls; a wait's estimate moves as the reviews ahead of it finish early or late. */
export function ReviewProgress(props: { elapsed: number; estimate: number; waiting: boolean; label: string }): JSX.Element {
  const [origin] = React.useState(() => performance.now() - props.elapsed * 1000);
  const [now, setNow] = React.useState(() => performance.now());
  React.useEffect(() => {
    const timer = window.setInterval(() => setNow(performance.now()), 100);
    return () => window.clearInterval(timer);
  }, []);
  const share = progressShare((now - origin) / 1000, props.estimate);
  return (
    <span className="review-progress" role="progressbar" aria-label={props.label}
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share * 100)}>
      <span className={props.waiting ? 'review-progress-fill waiting' : 'review-progress-fill'}
        style={{ width: `${(props.waiting ? 1 - share : share) * 100}%` }} />
    </span>
  );
}
