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
export { lazyComponent, pageImport } from './pageImport';
export type { CanvasLayout } from './canvasLayout';
export { CanvasCaption, CanvasFrame } from './CanvasFrame';
export { WheelTravel, arrowMove, replayMoves, replayStops } from './replaySteps';
export type { ReplayMoves } from './replaySteps';
export { useHoldToPeek, useReplayInput } from './tableInput';
export type { HoldToPeek } from './tableInput';
export {
  ActionWithError,
  CloseButton,
  DebugCanvas,
  ErrorBubble,
  GamePaneHeader,
  HomeHeader,
  StepIcon,
  ThemeCorner,
  chooseTheme,
} from './chrome';
export type {
  ActionWithErrorProps,
  CloseButtonProps,
  ErrorBubbleProps,
  GamePaneHeaderProps,
  HomeHeaderProps,
  StepIconProps,
} from './chrome';
export { SERIES_STACK, seriesColor, seriesFor, seriesInOrder } from './series';
export type { Series, SeriesKind } from './series';
export {
  LANGUAGES,
  LANGUAGE_NAMES,
  catalogProblems,
  detectLanguage,
  formatShortDate,
  isLanguage,
} from './i18n';
export type { Catalog, CatalogCheckOptions, Language } from './i18n';
export {
  LanguageProvider,
  LanguagePicker,
  useDocumentTitle,
  useLanguage,
  useStrings,
} from './language';
export { readChosenTheme, SYSTEM_DARK, type ThemeChoice } from './theme';
export { initialLanguage } from './i18n';
export { THEME_BEFORE_PAINT, type Theme } from './theme';
export { canvasLayout, type PortraitForm } from './canvasLayout';
