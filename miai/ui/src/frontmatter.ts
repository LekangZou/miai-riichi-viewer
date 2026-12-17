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
// A Markdown document's head, apart from the renderer (markdown.tsx): the homes read their changelog's newest date
// without carrying the renderer, which comes with the reading pages.

/** A Markdown document split into its frontmatter (`key: value` lines between `---` fences) and its body. */
export function parseFrontmatter(source: string): { meta: Record<string, string>; body: string } {
  const head = source.match(/^---\n([\s\S]*?)\n---\n?/);
  if (head === null) return { meta: {}, body: source };
  const meta: Record<string, string> = {};
  for (const line of head[1].split('\n')) {
    const colon = line.indexOf(':');
    if (colon > 0) meta[line.slice(0, colon).trim()] = line.slice(colon + 1).trim();
  }
  return { meta, body: source.slice(head[0].length) };
}

/** The date of a changelog's newest entry: its first `## YYYY-MM-DD` heading. */
export function latestChangelogDate(source: string): string {
  const entry = source.match(/^##\s+(\d{4}-\d{2}-\d{2})/m);
  if (entry === null) throw new Error('The changelog has no "## YYYY-MM-DD" entry.');
  return entry[1];
}

/** The day a frontmatter date (`updated: YYYY-MM-DD`, `created: …`) names, as a UTC date. */
export function frontmatterDate(value: string): Date {
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (day === null) throw new Error(`"${value}" is not a YYYY-MM-DD date.`);
  return new Date(Date.UTC(Number(day[1]), Number(day[2]) - 1, Number(day[3])));
}
