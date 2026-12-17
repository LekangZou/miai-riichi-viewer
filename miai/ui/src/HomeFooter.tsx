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
import { ThemeCorner } from './chrome';
import { formatShortDate } from './i18n';
import { LanguagePicker, useLanguage, useStrings } from './language';
import { chromeStrings } from './strings';

export interface HomeFooterProps {
  navigate: (path: string) => void;
  /** The newest changelog entry's date, `YYYY-MM-DD`, shown beside the changelog link. */
  updated: string;
  /** A partner credited after the author ("Built by @nanomena · A joint project with …"). */
  partner?: { name: string; href: string };
}

/** The Miai arcade: the hub every game's home page links back to. */
const ARCADE_URL = 'https://miai.moe/arcade';
/** One privacy policy and one status page for every game, on miai.moe. */
const PRIVACY_URL = 'https://miai.moe/privacy';
const HEALTH_URL = 'https://miai.moe/health';
/** Each game server's action API documentation. */
const API_DOCS_PATH = '/api/act/docs';

/** Under the home-page card: the changelog and the credit on the first line, the links every game shares (all games,
 * privacy policy, API, service status, report a problem) on the second, and the language picker last; the day/night
 * corner, fixed to the window's bottom-right, is mounted here so only the homes carry it. */
export function HomeFooter(props: HomeFooterProps): JSX.Element {
  const { language } = useLanguage();
  const t = useStrings(chromeStrings);
  return (
    <footer className="home-footer">
      <div className="home-footer-links">
        <a
          href="/changelog"
          onClick={e => { e.preventDefault(); props.navigate('/changelog'); }}
        >{t.changelog}</a>
        {` ${formatShortDate(props.updated, language)} · ${t.builtBy} `}
        <a
          href="https://github.com/nanomena"
          target="_blank"
          rel="noopener noreferrer"
        >@nanomena</a>
        {props.partner && (() => {
          // The partner's link sits where the phrase names it: before or after the words, by language.
          const [before, after] = t.jointWith.split('{name}');
          return (
            <>
              {` · ${before}`}
              <a href={props.partner.href} target="_blank" rel="noopener noreferrer">{props.partner.name}</a>
              {after}
            </>
          );
        })()}
      </div>
      <nav className="home-footer-nav">
        <a href={ARCADE_URL}>{t.home}</a>
        {' · '}
        <a href={PRIVACY_URL}>{t.privacy}</a>
        {' · '}
        <a href={API_DOCS_PATH}>{t.api}</a>
        {' · '}
        <a href={HEALTH_URL}>{t.serviceStatus}</a>
        {' · '}
        <a href="https://github.com/nanomena/miai-riichi-viewer/issues">
          {t.reportProblem}
        </a>
      </nav>
      <div className="home-footer-language">
        <LanguagePicker />
      </div>
      <ThemeCorner />
    </footer>
  );
}
