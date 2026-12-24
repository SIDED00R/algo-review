import {readFileSync} from 'node:fs';

import js from '@eslint/js';
import globals from 'globals';

// index.html 이 CDN 에서 읽는 라이브러리.
const LIBRARY_NAMES = [
  'Chart',
  'CodeMirror',
  'DOMPurify',
  'marked',
  'renderMathInElement',
];

// 모듈이 아니라 index.html 이 차례로 읽는 일반 script 라 파일끼리 전역 이름을 나눠 쓴다.
// 선언한 파일 → 다른 파일이 쓰는 이름. 선언한 파일에는 넣지 않는다 — 넣으면 no-redeclare 가 자기 선언을 전역 재선언으로 본다.
// 새 이름을 다른 파일에서 쓰면 no-undef 가 여기에 넣으라고 알린다. window. 을 붙여 쓰는 이름은 알리지 못한다.
const SHARED_NAMES_BY_FILE = {
  'activity-calendar.js': [
    'bindActivityCaption',
    'buildActivityHtml',
    'countStreakDays',
    'countSubmissionsByDate',
    'countWeekSubmissions',
    'getDateKey',
    'getDayFromToday',
    'getWeekStartOffset',
  ],
  'api-requests.js': [
    'buildListQuery',
    'buildProblemUrl',
    'fetchJsonOk',
    'getTierGroupParameters',
    'lookupProblem',
    'postJson',
  ],
  'application-metadata.js': [
    'APPLICATION_METADATA',
    'fillDataOptions',
    'fillSelect',
    'findLevel',
    'findLevelGroup',
    'getLanguageMode',
    'getLevelGroups',
    'getLevels',
    'getRunLanguageLabel',
    'getTierFilterGroups',
    'isSqlRunLanguage',
  ],
  'chart-canvas.js': [
    'buildChartOptions',
    'convertHexToRgba',
    'destroyChart',
    'drawChart',
  ],
  'code-diff.js': ['buildCodeDiffHtml'],
  'editor.js': ['codeMirrorEditors', 'getEditorValue', 'setEditorValue'],
  'history.js': ['loadHistory', 'openHistoryTab'],
  'home.js': ['loadHome', 'refreshHome'],
  'import-history.js': [
    'loadImportedHistory',
    'refreshImportList',
    'selectedImportKeys',
  ],
  'import-sources.js': [
    'buildGithubPushText',
    'buildImportCountText',
    'loadImportSources',
  ],
  'language-detection.js': ['detectLanguage'],
  'language-solutions.js': [
    'fillSavedSolution',
    'getViewerSolutionLanguage',
    'renderLanguageSolutionsBox',
    'startViewerSolutionMode',
    'stopViewerSolutionMode',
  ],
  'leetcode-judge.js': ['renderLeetcodeRun', 'runLeetcodeSamples'],
  'load-submission.js': ['confirmEditorOverwrite', 'fillReviewForm'],
  'local-storage.js': ['readLocalStorage', 'writeLocalStorage'],
  'modal-accessibility.js': [
    'closeOpenModals',
    'recoverModalFocus',
    'registerModal',
  ],
  'pane-splitter.js': ['attachPaneSplitter'],
  'problem-ask.js': ['buildProblemContextText', 'resetProblemAsk'],
  'problem-display.js': [
    'PENDING_EFFICIENCY',
    'buildEfficiencyHtml',
    'buildHexagonHtml',
    'buildLevelBadgeHtml',
    'buildProblemAttributes',
    'findEfficiency',
    'findProblemLevel',
    'getEfficiencyClass',
    'getEfficiencyLabel',
    'getLevelItems',
    'getPlatformLabel',
    'getPlatformSpecification',
    'getProblemLabel',
    'getProblemName',
    'getProblemUrl',
  ],
  'problem-hint.js': ['resetProblemHints', 'showProblemHints'],
  'problem-marks.js': [
    'bindProblemMark',
    'buildFavoriteButtonHtml',
    'buildNoteHtml',
    'flushProblemNote',
  ],
  'problem-modal.js': [
    'closeProblemModal',
    'currentProblem',
    'openProblemModal',
    'setReviewOutcome',
  ],
  'problem-panels.js': [
    'refreshProblemPanels',
    'resetProblemPanels',
    'unlockStatementPanels',
  ],
  'problems.js': ['loadProblems', 'openProblemsTab'],
  'recommend-feedback.js': [
    'askDifficulty',
    'rememberRecommendedProblem',
    'showDislikeButton',
  ],
  'recommend.js': [
    'loadRecommendations',
    'openRecommendTab',
    'openRecommendations',
    'openSavedProblems',
  ],
  'report.js': ['loadReports'],
  'review-detail.js': [
    'buildReviewFeedbackHtml',
    'buildReviewProblemHtml',
    'buildReviewSummaryHtml',
    'showSimilarWeaknesses',
  ],
  'review-draft.js': ['finishReviewDraft', 'settleReviewDraft'],
  'review-modal.js': ['buildLedgerHtml', 'closeReviewModal', 'openReviewModal'],
  'review-rounds.js': [
    'clearReviewRounds',
    'finishPendingReview',
    'loadReviewRounds',
    'refreshWaitingRound',
    'startPendingReview',
  ],
  'review-samples.js': ['resetReviewRun'],
  'review.js': [
    'findReviewInputError',
    'platformSelect',
    'problemIdInput',
    'readReviewPayload',
    'setReviewSolveTime',
  ],
  'safe-html.js': [
    'escapeHtml',
    'renderMarkdown',
    'renderTextMath',
    'sanitizeHtml',
  ],
  'saved-problems.js': [
    'bindSaveButtons',
    'buildSaveButtonHtml',
    'rememberSavedProblems',
  ],
  'solve-timer.js': [
    'clearSolveTime',
    'readSolveSeconds',
    'startSolveTimer',
    'stopSolveTimer',
  ],
  'solved-charts.js': ['renderSolvedLevels', 'renderSolvedPeriods'],
  'statistics.js': ['loadStatistics'],
  'tabs.js': ['activateTab', 'closeNavigation', 'syncWorkingLayout'],
  'theme.js': ['toggleTheme'],
  'tier-chart.js': ['loadTierChart'],
  'time-format.js': [
    'formatDuration',
    'formatLocalDate',
    'formatLocalDateTime',
    'formatLocalMonthDayTime',
    'padTwoDigits',
    'parseStoredTime',
  ],
  'ui-controls.js': [
    'buildIconHtml',
    'debounce',
    'linkTierFilter',
    'makeRowActivatable',
    'markActiveButton',
    'readCssPixels',
    'renderPager',
    'setLoading',
    'showError',
  ],
  'viewer-draft.js': ['bindDraft', 'setDraftBlank', 'unbindDraft'],
  'viewer-samples.js': [
    'SAMPLE_VERDICT_LABELS',
    'cancelSampleRun',
    'clearSampleResults',
    'currentRunToken',
    'getSampleVerdict',
    'resetRunButton',
    'runSampleCase',
    'showRunSummary',
  ],
};

// 선언한 파일 밖에서 값을 바꾸는 이름. 나머지는 읽기 전용이라 다른 파일이 덮어쓰면 no-global-assign 이 잡는다.
const WRITABLE_NAMES = new Set(['currentRunToken']);

function buildGlobals(names) {
  return Object.fromEntries(
    names.map(name => [
      name,
      WRITABLE_NAMES.has(name) ? 'writable' : 'readonly',
    ])
  );
}

// 목록에 남은 낡은 이름은 다른 파일의 미정의 호출을 가린다 — 선언이 없으면 설정을 읽을 때 멈춘다.
for (const [file, names] of Object.entries(SHARED_NAMES_BY_FILE)) {
  const source = readFileSync(
    new URL(`static/js/${file}`, import.meta.url),
    'utf8'
  );
  for (const name of names) {
    const declaration = new RegExp(
      `^(?:(?:async\\s+)?function|const|let|class)\\s+${name}\\b|\\bwindow\\.${name}\\s*=`,
      'm'
    );
    if (!declaration.test(source)) {
      throw new Error(
        `SHARED_NAMES_BY_FILE: static/js/${file} 에 ${name} 선언이 없습니다`
      );
    }
  }
}

export default [
  js.configs.recommended,
  {
    rules: {
      curly: ['error', 'multi-line'],
      eqeqeq: 'error',
      'no-var': 'error',
      'prefer-const': 'error',
    },
  },
  {
    files: ['static/js/**/*.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'script',
      globals: {...globals.browser, ...buildGlobals(LIBRARY_NAMES)},
    },
    rules: {
      // 최상위 이름은 다른 파일이 쓸 수 있어 함수 안의 이름만 본다.
      'no-unused-vars': ['error', {vars: 'local', args: 'none'}],
    },
  },
  {
    files: ['tests/js/**/*.mjs'],
    languageOptions: {globals: globals.node},
  },
  ...Object.entries(SHARED_NAMES_BY_FILE).map(([file, names]) => ({
    files: ['static/js/**/*.js'],
    ignores: [`static/js/${file}`],
    languageOptions: {globals: buildGlobals(names)},
  })),
];
