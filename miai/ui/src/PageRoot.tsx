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
import { HomeHeader } from './chrome';
import { LanguageProvider, useStrings } from './language';
import { chromeStrings } from './strings';
import { releaseHeldReload } from './heldReload';
import { describeError, reportProblem } from './problems';

function PageFailure(): JSX.Element {
  const t = useStrings(chromeStrings);
  return (
    <main className="page">
      <nav className="markdown-back"><a href="/">← {t.backToHome}</a></nav>
      <div role="alert"><HomeHeader title={t.errorPageRender} /></div>
      <p><button className="primary-button" type="button" onClick={() => window.location.reload()}>{t.reloadPage}</button></p>
    </main>
  );
}

class PageBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo): void {
    console.error('Page render failed', error, info);
    // A page reloaded for a new contract shows its failure, not the table it held.
    releaseHeldReload();
    reportProblem('render', describeError(error), error, info.componentStack ?? '');
  }

  render(): React.ReactNode {
    return this.state.failed ? <PageFailure /> : this.props.children;
  }
}

/** Every game mounts its pages here: language and one recoverable render-failure boundary, which reports the failure. */
export function PageRoot(props: { children: React.ReactNode }): JSX.Element {
  return <LanguageProvider><PageBoundary>{props.children}</PageBoundary></LanguageProvider>;
}
