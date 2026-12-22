function isSameOutput(actual, expected) {
  if (actual === expected) return true;
  const actualLines = actual.split('\n');
  const expectedLines = expected.split('\n');
  if (actualLines.length !== expectedLines.length) return false;
  return actualLines.every((actualLine, i) => {
    const expectedLine = expectedLines[i];
    if (actualLine.trimEnd() === expectedLine.trimEnd()) return true;
    const decimalPattern = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
    const actualText = actualLine.trim(),
      expectedText = expectedLine.trim();
    return (
      decimalPattern.test(actualText) &&
      decimalPattern.test(expectedText) &&
      Math.abs(parseFloat(actualText) - parseFloat(expectedText)) < 1e-6
    );
  });
}

// 수식 이미지 마커(⟦img:URL⟧)를 <img> 로 되살린다. escapeHtml 이후에 호출해야 URL 이
// 속성값으로 안전하고, http(s) 만 매치해 javascript: 스킴을 배제한다.
function restoreFormulaImages(html) {
  return html.replace(
    /⟦img:(https?:\/\/[^⟧\s]+)⟧/g,
    '<img src="$1" class="pm-formula-img" alt="수식">'
  );
}

// 인앱 뷰어를 여는 카드(.is-clickable)는 data-platform·data-ref·data-title·data-tier 를 갖는다.
function bindProblemClicks(rootElement) {
  rootElement.querySelectorAll('.is-clickable').forEach(card => {
    // 마우스뿐 아니라 키보드로도 열 수 있어야 한다 — div 라 기본 동작이 없다.
    makeRowActivatable(card, () => {
      openProblemModal(
        card.dataset.platform,
        card.dataset.ref,
        card.dataset.title,
        card.dataset.tier
      );
    });
  });
}

// 예제 실행 영역(실행 버튼·결과·커스텀 예제). samples 가 있는 응답에서만 보인다.
function setSampleUiVisible(visible) {
  for (const selector of [
    '#pm-run-btn',
    '#pm-custom-add-btn',
    '#pm-split-h',
    '#pm-pane-results',
  ]) {
    document.querySelector(selector).classList.toggle('hidden', !visible);
  }
  // 예제가 없으면 아래 패널·손잡이가 사라지므로 에디터 패널이 열을 채운다(.pm-editor-only).
  document
    .querySelector('#problem-modal .pm-right')
    .classList.toggle('pm-editor-only', !visible);
  refreshViewerEditor();
}

// 예제 결과에 따라 리뷰 버튼 문구를 바꾼다. 리뷰 버튼은 숨기지 않는다 — 예제가 실패해도
// (컴파일 오류·시간 초과·채점기 장애) 리뷰로는 넘어갈 수 있어야 한다.
function setReviewOutcome(allPassed) {
  const reviewButton = document.getElementById('pm-review-btn');
  if (allPassed) {
    reviewButton.textContent = 'AI 리뷰';
    reviewButton.title = '';
  } else {
    reviewButton.textContent = '예제는 틀렸지만 AI 리뷰';
    reviewButton.title =
      '일부 예제가 통과되지 않았습니다. 다중 정답 문제라면 진행해도 됩니다.';
  }
}

// 본문이 HTML 한 덩어리로 오는 응답(LeetCode). 서버가 번역한 HTML 을 정화해 그린다.
function renderHtmlStatement(data) {
  if (!data.content_html_ko) {
    return '<div class="alert">유료(Premium) 문제라 본문을 가져올 수 없습니다. 원래 사이트에서 확인하세요.</div>';
  }
  const notice = data.translated
    ? ''
    : '<p class="hint">번역에 실패해 원문을 표시합니다.</p>';
  return `${notice}<div class="pm-section-card pm-html">${sanitizeHtml(data.content_html_ko)}</div>`;
}

let currentProblem = null;

// 선택 언어의 기본 코드(LeetCode 공식 스텁)를 에디터에 채운다. 사용자가 쓴 코드는
// 덮지 않는다 — 비어 있거나, 직전에 이 함수가 채운 스텁 그대로일 때만 바꾼다. 문제 응답과 임시
// 저장본 조회가 둘 다 끝난 뒤에만 동작한다(임시 저장본이 스텁보다 우선이다).
function fillCodeSnippet() {
  const problem = currentProblem;
  if (!problem || !problem.snippets || !problem.draftChecked) return;
  const current = window.getEditorValue('pm-code');
  if (current.trim() && current !== problem.appliedSnippet) return;
  const snippet =
    problem.snippets[document.getElementById('pm-language').value] || '';
  window.setEditorValue('pm-code', snippet);
  // setEditorValue 는 들여쓰기를 바꾸므로 비교 기준은 에디터에서 다시 읽는다.
  problem.appliedSnippet = window.getEditorValue('pm-code');
  // 손대지 않은 스텁은 빈 코드로 취급한다 — 임시 저장하지 않고, 지운 저장본은 지워진다.
  window.setDraftBlank('pm-code', problem.appliedSnippet);
}

// 예제 실행 세대. 실행 중 모달을 닫거나 다른 문제를 열면 결과 노드가 사라지므로,
// 진행 중인 루프가 자기 세대가 지났는지 확인해 멈춘다.
let currentRunToken = 0;

function resetRunButton() {
  const runButton = document.getElementById('pm-run-btn');
  if (!runButton) return;
  runButton.disabled = false;
  runButton.textContent = '예제 실행';
  const submitButton = document.getElementById('pm-submit-btn');
  submitButton.disabled = false;
  submitButton.textContent = 'LeetCode에 제출';
}

// CodeMirror 는 자기 컨테이너 크기 변화를 감지하지 않는다 — 패널 크기가 바뀌면 직접 refresh 한다.
// refresh 는 change 를 내지 않아 임시 저장(draft.js)에 잡히지 않는다.
function refreshViewerEditor() {
  setTimeout(() => window.codeMirrorEditors['pm-code']?.refresh(), 0);
}

/** 머리줄 — 난이도, 제목, 사이트와 번호, 저장 버튼, 원래 사이트 링크. 문제를 열 때 한 번, 응답이 오면 다시 그린다.
 *  data 는 문제 응답이고, details 는 번호 뒤에 붙는 제한이나 분류다. */
function renderProblemHeader(problem, data = {}, details = []) {
  const record = {
    platform: problem.platform,
    problem_reference: problem.reference,
    // 식별자가 slug 인 플랫폼은 응답의 번호를 쓰고, 백준은 식별자가 곧 번호다.
    problem_id:
      data.problem_id ??
      (problem.platform === 'boj' ? problem.reference : undefined),
    problem_url: data.url,
    title: problem.title,
    tier_name: problem.tierName || data.difficulty,
  };
  document.getElementById('pm-difficulty').innerHTML = buildHexagonHtml(
    problem.platform,
    record,
    'hexagon-sm'
  );
  document.getElementById('pm-title').textContent =
    problem.title || getProblemName(record);
  document.getElementById('pm-meta').textContent = [
    getProblemName(record),
    ...details,
  ]
    .filter(Boolean)
    .join(', ');
  const saveBox = document.getElementById('pm-save');
  saveBox.innerHTML = `<span ${buildProblemAttributes(problem.platform, record)}>${buildSaveButtonHtml(record)}</span>`;
  bindSaveButtons(saveBox);
  document.getElementById('pm-link').innerHTML =
    `<a class="icon-button" href="${escapeHtml(getProblemUrl(record))}" target="_blank" rel="noopener noreferrer"
      title="원래 사이트에서 열기" aria-label="원래 사이트에서 열기">${buildIconHtml('external')}</a>`;
}

// 응답을 받기 전의 빈 뷰어 — 앞 문제의 본문·예제 결과·커스텀 예제를 지운다.
function resetProblemModal(problem) {
  document.getElementById('problem-modal').classList.remove('hidden');
  syncWorkingLayout();
  renderProblemHeader(problem);
  document.getElementById('pm-loading').classList.remove('hidden');
  document.getElementById('pm-loading').innerHTML =
    '<span class="spinner"></span> 문제 불러오는 중...';
  document.getElementById('pm-statement').classList.add('hidden');
  document.getElementById('pm-statement').innerHTML = '';
  document.getElementById('pm-test-results').innerHTML = '';
  showRunSummary(0, 0);
  document.getElementById('pm-custom-cases').innerHTML = '';
  customCaseCount = 0;
  // 진행 중인 예제 실행을 무효화하고 버튼을 되돌린다.
  currentRunToken++;
  resetRunButton();
  // 응답을 받기 전에는 예제 실행 영역을 숨긴다 — 예제가 없는 플랫폼에서 버튼이 잠깐 보였다 사라진다.
  setSampleUiVisible(false);
  document.getElementById('pm-submit-btn').classList.add('hidden');
  setReviewOutcome(true);
}

function applyProblemData(data) {
  // 예제는 CF·백준(stdin/stdout, 이 앱의 실행기)과 LeetCode(judge: 'leetcode', LeetCode 채점기)에 있다.
  // 없는 응답은 실행 영역을 숨긴 채 둔다. 제출 버튼은 채점기가 있는 플랫폼에만 보인다.
  const hasSamples = Array.isArray(data.samples);
  currentProblem.samples = hasSamples ? data.samples : [];
  currentProblem.judge = data.judge || null;
  // sections 는 GitHub push 의 README 본문이 된다(review.js). LeetCode 는 본문이 HTML 한 덩어리라
  // 서버가 텍스트판(statement_text_ko)을 따로 준다 — 없으면 push 서버가 영문 원문을 긁어 넣는다.
  currentProblem.sections =
    data.statement_sections_ko ||
    (data.statement_text_ko ? {statement: data.statement_text_ko} : {});
  currentProblem.snippets = data.code_snippets || {};
  setSampleUiVisible(hasSamples);
  document
    .getElementById('pm-submit-btn')
    .classList.toggle('hidden', currentProblem.judge !== 'leetcode');
}

// SQL 언어는 SQL 을 받는 플랫폼에서만 고를 수 있고, Database 문제면 기본값이다.
function applyViewerLanguage(specification, category) {
  const languageSelect = document.getElementById('pm-language');
  const sqlValues = APPLICATION_METADATA.run_languages
    .filter(language => language.sql_only)
    .map(language => language.value);
  for (const option of languageSelect.options) {
    if (sqlValues.includes(option.value))
      option.hidden = !specification.supportsSql;
  }
  // 언어별 풀이 모드는 고른 언어 그대로다(language-solutions.js).
  const solutionLanguage = getViewerSolutionLanguage();
  if (solutionLanguage) languageSelect.value = solutionLanguage;
  else if (category === 'Database') languageSelect.value = sqlValues[0];
  else if (sqlValues.includes(languageSelect.value))
    languageSelect.value = APPLICATION_METADATA.run_languages.find(
      language => !language.sql_only
    ).value;
  // editor.js 가 CodeMirror 모드를 바꾸고, 아래 change 리스너가 기본 코드를 채운다.
  languageSelect.dispatchEvent(new Event('change'));
}

function buildSamplesHtml(samples) {
  return samples
    .map(
      (sample, i) => `
      <div class="pm-sample">
        <div><h3>예제 입력 ${i + 1}</h3><pre class="pm-pre">${escapeHtml(sample.input)}</pre></div>
        <div><h3>예제 출력 ${i + 1}</h3><pre class="pm-pre">${escapeHtml(sample.output)}</pre></div>
      </div>`
    )
    .join('');
}

const PROBLEM_SECTIONS = [
  {key: 'statement', label: '문제'},
  {key: 'input', label: '입력'},
  {key: 'output', label: '출력'},
  {key: 'limit', label: '제한'},
  {key: 'note', label: '노트'},
  {key: 'hint', label: '힌트'},
];

function formatSectionText(sectionText) {
  const parts = sectionText.split(/(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)/);
  return parts
    .map((part, i) => {
      // 수식 구간도 escape 한다 — KaTeX 는 엔티티가 디코딩된 DOM 텍스트를 읽으므로
      // 렌더링에는 영향이 없고, 본문을 통한 스크립트 주입을 막는다.
      if (i % 2 === 1) return escapeHtml(part);
      let text = part;
      if (i > 0) text = text.replace(/^\n+/, '');
      if (i < parts.length - 1) text = text.replace(/\n+$/, '');
      return restoreFormulaImages(escapeHtml(text).replace(/\n/g, '<br>'));
    })
    .join('');
}

// 백준은 섹션이 원문 HTML 로 온다(statement_sections_html) — 정화해 그대로 그린다.
// CF 는 번역 텍스트(statement_sections_ko)라 이스케이프하고 수식 구간만 살린다.
function buildSectionsHtml(data) {
  const htmlSections = data.statement_sections_html;
  const sections = htmlSections || data.statement_sections_ko || {};
  return PROBLEM_SECTIONS.filter(({key}) => sections[key])
    .map(({key, label}) => {
      if (htmlSections) {
        return `
        <div class="pm-section-card">
          <h3>${label}</h3>
          <div class="pm-html">${sanitizeHtml(sections[key])}</div>
        </div>`;
      }
      return `
        <div class="pm-section-card">
          <h3>${label}</h3>
          <div class="pm-text">${formatSectionText(sections[key])}</div>
        </div>`;
    })
    .join('');
}

function renderStatementMath(statementElement, hasHtmlSections) {
  if (typeof renderMathInElement === 'undefined') return;
  const delimiters = [
    {left: '$$', right: '$$', display: true},
    {left: '$', right: '$', display: false},
  ];
  // 백준 본문은 MathJax 구분자 \[…\]·\(…\) 도 쓴다.
  if (hasHtmlSections) {
    delimiters.push(
      {left: '\\[', right: '\\]', display: true},
      {left: '\\(', right: '\\)', display: false}
    );
  }
  renderMathInElement(statementElement, {delimiters, throwOnError: false});
}

function renderProblemStatement(data) {
  const statementElement = document.getElementById('pm-statement');
  if (!data.statement_sections_ko) {
    statementElement.innerHTML = renderHtmlStatement(data);
    statementElement.classList.remove('hidden');
    return;
  }
  statementElement.innerHTML =
    buildSectionsHtml(data) + buildSamplesHtml(data.samples);
  // 본문 링크는 새 탭으로 연다 — 같은 탭으로 이동하면 앱이 닫힌다.
  statementElement.querySelectorAll('.pm-html a[href]').forEach(link => {
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  });
  statementElement.classList.remove('hidden');
  renderStatementMath(statementElement, Boolean(data.statement_sections_html));
}

// snippets 는 응답이 오면 언어 → 기본 코드 사전이 된다(없는 플랫폼은 빈 사전). draftChecked 는
// 임시 저장본 조회가 끝나면 선다. appliedSnippet 은 fillCodeSnippet 이 마지막에 채운 값이다.
function createViewerProblem(platform, reference, title, tierName) {
  return {
    platform,
    reference,
    title,
    tierName,
    samples: [],
    judge: null,
    snippets: null,
    draftChecked: false,
    appliedSnippet: undefined,
  };
}

/**
 * 문제 뷰어를 연다.
 * @param {object} [options]
 * @param {string} [options.solutionLanguage]  언어별 풀이 모드로 열 실행 언어 값(language-solutions.js). 없으면 일반 모드다.
 */
async function openProblemModal(
  platform,
  reference,
  title,
  tierName,
  options = {}
) {
  // 열려 있던 문제의 자리를 먼저 뗀다 — 아래에서 에디터를 비우고 언어를 바꾸면 그 값이 옛 문제의 저장본을 덮는다.
  window.unbindDraft('pm-code');
  const specification = getPlatformSpecification(platform);
  const problem = createViewerProblem(platform, reference, title, tierName);
  currentProblem = problem;
  // 질문 대화는 문제마다 새로 시작한다(problem-ask.js).
  resetProblemAsk(problem);
  resetProblemHints(problem);
  resetProblemPanels(problem);
  resetProblemModal(problem);
  const solutionLanguage = options.solutionLanguage;
  // 언어별 풀이는 이미 푼 문제를 옮겨 쓰는 것이라 풀이 시간을 재지 않는다.
  startSolveTimer(platform, reference, !solutionLanguage);
  const solutionsLoaded = startViewerSolutionMode(
    problem,
    tierName,
    solutionLanguage
  );
  window.setEditorValue('pm-code', '');
  // 임시 저장 키는 문제마다(언어별 풀이 모드는 언어마다) 다르다. bindDraft 는 에디터를 비운 뒤에 부른다.
  // 조회가 끝난 뒤에야 기본 코드를 채울 수 있다 — 먼저 채우면 저장본 복원이 "이미 내용 있음"으로 막힌다.
  const draftKey = solutionLanguage
    ? `${platform}:${reference}:${solutionLanguage}`
    : `${platform}:${reference}`;
  Promise.all([
    window.bindDraft('pm-code', draftKey, problem),
    solutionsLoaded,
  ]).then(() => {
    if (currentProblem !== problem) return;
    problem.draftChecked = true;
    // 임시 저장본이 먼저고, 없으면 저장된 풀이, 그것도 없으면 기본 코드다.
    fillSavedSolution(problem);
    fillCodeSnippet();
  });
  await loadViewerProblem(problem, specification);
}

/** 문제 본문을 받아 그린다. 실패하면 로딩 자리에 안내를 띄운다. */
async function loadViewerProblem(problem, specification) {
  try {
    const data = await fetchJsonOk(
      specification.getViewerUrl(problem.reference),
      undefined,
      '문제 로딩 실패'
    );

    // 응답이 아직 유효한지 확인한다 — /api/problem/cf 는 수 초~십수 초라, 늦은 응답이
    // 나중에 연 문제의 본문·samples·sections 를 덮는다.
    if (currentProblem !== problem) return;

    applyProblemData(data);
    applyViewerLanguage(specification, data.category);
    problem.title = data.title;
    renderProblemHeader(problem, data, [
      data.time_limit,
      data.memory_limit,
      data.category,
    ]);
    document.getElementById('pm-loading').classList.add('hidden');
    renderProblemStatement(data);
    unlockStatementPanels();
    showProblemHints();
  } catch (e) {
    // 성공 경로와 같은 세대 가드 — 없으면 늦게 도착한 실패가 다른 모달에 그려진다.
    if (currentProblem !== problem) return;
    document.getElementById('pm-loading').innerHTML =
      `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
  }
}

function closeProblemModal() {
  document.getElementById('problem-modal').classList.add('hidden');
  syncWorkingLayout();
  flushProblemNote();
  stopSolveTimer();
  // unbindDraft 는 대기 중인 임시 저장을 먼저 보낸다. 홈의 '이어서 풀기'는 그 저장이 끝난 뒤에 바뀐다.
  window.unbindDraft('pm-code').then(refreshHome);
  // 언어 고정은 그 뒤에 푼다 — 먼저 풀면 보낸 임시 저장본에 바뀐 언어가 실린다.
  stopViewerSolutionMode();
  // 진행 중인 예제 실행이 사라진 노드를 건드리지 않게 세대를 넘긴다.
  currentRunToken++;
  resetRunButton();
}

let customCaseCount = 0;

function addCustomCase() {
  const id = ++customCaseCount;
  const caseElement = document.createElement('div');
  caseElement.className = 'pm-custom-case';
  caseElement.id = `pm-custom-${id}`;
  // LeetCode 는 stdin 이 아니라 함수 인자(한 줄씩)고, 기대 출력은 채점기가 정답 코드로 계산해
  // 주므로 입력 칸만 둔다.
  const usesLeetcodeJudge = currentProblem?.judge === 'leetcode';
  const outputFieldHtml = usesLeetcodeJudge
    ? ''
    : `
      <div>
        <label class="label" for="pm-custom-output-${id}">정답</label>
        <textarea id="pm-custom-output-${id}" class="code-text" placeholder="나와야 하는 출력"></textarea>
      </div>`;
  const inputHint = usesLeetcodeJudge
    ? '인자당 한 줄. 예)\n[2,7,11,15]\n9'
    : '넣어 볼 입력';
  caseElement.innerHTML = `
    <div class="pm-custom-case-row">
      <div>
        <label class="label" for="pm-custom-input-${id}">입력</label>
        <textarea id="pm-custom-input-${id}" class="code-text" placeholder="${inputHint}"></textarea>
      </div>${outputFieldHtml}
    </div>
    <button type="button" class="btn-ghost is-quiet" data-remove-case="${id}">이 입력 지우기</button>`;
  document.getElementById('pm-custom-cases').appendChild(caseElement);
  document.getElementById(`pm-custom-input-${id}`).focus();
}

function removeCustomCase(id) {
  document.getElementById(`pm-custom-${id}`)?.remove();
  // 삭제 버튼이 포커스를 가진 채 사라진다. 노드 제거는 focusout 을 발화시키지 않아
  // modal-accessibility 가 잡지 못하므로 여기서 직접 회수한다.
  recoverModalFocus(document.getElementById('problem-modal'));
}

function getCustomCases() {
  return [...document.querySelectorAll('.pm-custom-case')].map(caseElement => {
    const id = caseElement.id.match(/pm-custom-(\d+)/)[1];
    return {
      input: document.getElementById(`pm-custom-input-${id}`)?.value ?? '',
      output: document.getElementById(`pm-custom-output-${id}`)?.value ?? '',
    };
  });
}

// 실행기 응답 → 판정. exit_code -1 은 실행기의 시간 초과·실행 환경 없음 응답(stderr 가 `[…]` 마커로 시작한다,
// executor/runner.py)이기도 하고 SIGHUP 으로 죽은 프로그램의 returncode(-시그널 번호)이기도 하다 — 마커가 있을 때만
// 앞의 둘로 가르고, 그 외 0 이 아니면 프로그램이 비정상 종료한 것이다(stage 가 'compile' 이면 컴파일이나 링크가 실패한 것).
const SAMPLE_VERDICT_LABELS = {
  pass: '통과',
  mismatch: '출력 불일치',
  runtime: '런타임 오류',
  compile: '컴파일 오류',
  timeout: '시간 초과',
  unavailable: '실행 불가',
};

function getSampleVerdict(result, matched) {
  const errorOutput = result.stderr || '';
  if (result.exit_code === -1) {
    if (
      errorOutput.startsWith('[시간 초과') ||
      errorOutput.startsWith('[컴파일 시간 초과')
    )
      return 'timeout';
    if (
      errorOutput.startsWith('[Python 실행 환경을 찾을 수 없습니다]') ||
      errorOutput.startsWith('[g++ 컴파일러를 찾을 수 없습니다]') ||
      errorOutput.startsWith('[Go 컴파일러를 찾을 수 없습니다]') ||
      errorOutput.startsWith('[rustc 컴파일러를 찾을 수 없습니다]')
    )
      return 'unavailable';
  }
  if (result.exit_code !== 0)
    return result.stage === 'compile' ? 'compile' : 'runtime';
  return matched ? 'pass' : 'mismatch';
}

// 케이스 하나의 결과 마크업. stderr 는 stdout 유무와 무관하게 자기 블록에 보인다 — 통과했으면 접혀 있고
// (경고·디버그 출력일 뿐이다), 아니면 열려 있다. 부분 출력은 '내 출력' 에 그대로 남는다.
function renderSampleResult(sample, label, result) {
  const actual = (result.stdout || '').trimEnd();
  const expected = sample.output.trimEnd();
  const verdict = getSampleVerdict(result, isSameOutput(actual, expected));
  const passed = verdict === 'pass';
  const exitHtml =
    result.exit_code !== 0
      ? `<span class="tc-exit">exit ${result.exit_code}</span>`
      : '';
  const inputHtml = passed
    ? ''
    : `<div><b>입력</b><pre>${escapeHtml(sample.input)}</pre></div>`;
  const detailHtml = `
      <div class="tc-detail">
        ${inputHtml}
        <div><b>내 출력</b><pre>${escapeHtml(actual || '(없음)')}</pre></div>
        <div><b>정답</b><pre>${escapeHtml(expected)}</pre></div>
      </div>`;
  const errorOutputHtml = result.stderr
    ? `
      <details class="tc-stderr"${passed ? '' : ' open'}>
        <summary>오류 출력 (stderr)</summary>
        <pre>${escapeHtml(result.stderr)}</pre>
      </details>`
    : '';
  const html = `
      <div class="test-case ${passed ? 'pass' : 'fail'}" data-verdict="${verdict}" data-exit-code="${result.exit_code}">
        <span class="tc-badge">${SAMPLE_VERDICT_LABELS[verdict]}</span>${label}
        <span class="tc-time">${result.elapsed_milliseconds}ms</span>${exitHtml}
        ${detailHtml}${errorOutputHtml}
      </div>`;
  return {passed, html};
}

/** 버튼 줄의 한 줄 요약 — 몇 개 통과했는지. total 이 0 이면 지운다. */
function showRunSummary(passedCount, total) {
  const summary = document.getElementById('pm-run-summary');
  const isAllPassed = passedCount === total;
  summary.className = isAllPassed ? 'ok' : 'bad';
  const text = isAllPassed
    ? `예제 ${total}개 통과`
    : `예제 ${total}개 중 ${passedCount}개 통과`;
  summary.innerHTML = total
    ? `${buildIconHtml(isAllPassed ? 'check' : 'close')}${text}`
    : '';
}

// 기본 예제 뒤에 직접 입력을 붙인 실행 목록.
function collectRunCases() {
  const builtinSamples = currentProblem?.samples || [];
  return [
    ...builtinSamples.map(sample => ({...sample, isCustom: false})),
    ...getCustomCases().map(customCase => ({
      input: customCase.input,
      output: customCase.output,
      isCustom: true,
    })),
  ];
}

// 예제 하나를 실행기로 돌려 결과 마크업을 만든다.
async function runSampleCase(sample, label, code, language) {
  try {
    const result = await fetchJsonOk(
      '/api/execute',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          code,
          language,
          stdin: sample.input,
          timeout_seconds: 5,
        }),
      },
      '실행 실패'
    );
    return renderSampleResult(sample, label, result);
  } catch (e) {
    return {
      passed: false,
      html: `<div class="test-case fail"><span class="tc-badge">실패</span>${label}: ${escapeHtml(e.message)}</div>`,
    };
  }
}

// 예제를 차례로 실행하며 결과 칸을 채운다. 세대가 갈리면 null 을, 끝까지 돌면 전부 통과했는지를 돌려준다.
async function runCasesInOrder(allCases, code, language, runToken) {
  const resultsElement = document.getElementById('pm-test-results');
  const builtinCount = allCases.filter(runCase => !runCase.isCustom).length;
  let passedCount = 0;
  for (let i = 0; i < allCases.length; i++) {
    if (runToken !== currentRunToken) return null;
    const sample = allCases[i];
    const caseElementId = `tc-${i}`;
    const label = sample.isCustom
      ? `직접 입력 ${i - builtinCount + 1}`
      : `예제 ${i + 1}`;
    resultsElement.insertAdjacentHTML(
      'beforeend',
      `<div class="test-case pending" id="${caseElementId}"><span class="spinner spinner-sm"></span> ${label} 실행 중...</div>`
    );
    const rendered = await runSampleCase(sample, label, code, language);
    if (rendered.passed) passedCount++;
    if (runToken !== currentRunToken) return null;
    // 노드가 사라졌을 수 있다. 확인 없이 쓰면 TypeError 가 함수를 탈출해
    // 아래 버튼 복원에 도달하지 못하고 버튼이 진행 중 상태로 고착된다.
    const caseElement = document.getElementById(caseElementId);
    if (caseElement) caseElement.outerHTML = rendered.html;
  }
  showRunSummary(passedCount, allCases.length);
  return passedCount === allCases.length;
}

async function runSamples() {
  const allCases = collectRunCases();
  const code = window.getEditorValue('pm-code').trim();
  const resultsElement = document.getElementById('pm-test-results');

  if (!code) {
    resultsElement.innerHTML =
      '<div class="alert">코드를 먼저 써 주세요.</div>';
    return;
  }
  if (!allCases.length) {
    resultsElement.innerHTML =
      '<div class="alert">예제가 없습니다. 직접 입력을 눌러 넣어 볼 입력을 더하세요.</div>';
    return;
  }

  const language = document.getElementById('pm-language').value;
  // LeetCode 는 이 앱의 실행기가 아니라 LeetCode 채점기가 한 번에 전부 돌린다(leetcode-judge.js).
  if (currentProblem?.judge === 'leetcode') {
    return runLeetcodeSamples(allCases, code, language);
  }
  const runButton = document.getElementById('pm-run-btn');
  runButton.disabled = true;
  runButton.textContent = '실행 중...';
  resultsElement.innerHTML = '';
  showRunSummary(0, 0);
  setReviewOutcome(true);

  // 이 실행이 아직 유효한지 판단하는 세대 토큰. 실행 중(케이스당 최대 5초) 모달을 닫고
  // 다른 문제를 열면 결과 노드가 사라지므로, 갈렸으면 루프를 멈춘다.
  const runToken = ++currentRunToken;
  let allPassed;
  try {
    allPassed = await runCasesInOrder(allCases, code, language, runToken);
  } finally {
    // 내 세대일 때만 되돌린다 — 무효화된 옛 실행의 늦은 응답이 진행 중인 실행의 버튼을
    // 활성으로 만들면 안 된다.
    if (runToken === currentRunToken) resetRunButton();
  }
  if (allPassed !== null) setReviewOutcome(allPassed);
}

// 뷰어의 코드를 리뷰 폼으로 넘긴다. 폼 채우기·탭 전환·#code-language 의 change 발생은
// 전부 fillReviewForm 이 담당한다.
function proceedToReview() {
  if (!currentProblem) return;
  // fillReviewForm 진입점 넷이 같은 규약을 따른다 — 여기만 확인을 건너뛰어
  // 메인 에디터에 작성 중이던 코드가 무경고로 날아간다.
  if (!confirmEditorOverwrite()) return;
  // 닫기 전에 읽는다 — 닫으면 언어별 풀이 모드의 언어 고정이 풀리며 선택이 바뀌고,
  // 손대지 않은 스텁은 바뀐 언어의 스텁으로 바뀐다.
  const viewerLanguage = document.getElementById('pm-language').value;
  const code = window.getEditorValue('pm-code');
  const seconds = readSolveSeconds();
  const {platform, reference} = currentProblem;
  closeProblemModal();
  fillReviewForm({
    platform,
    problem_reference: reference,
    code,
    // 뷰어 언어 값(python3) → 리뷰 폼의 언어 값(Python 3).
    language: APPLICATION_METADATA.run_languages.find(
      language => language.value === viewerLanguage
    )?.review_language,
  });
  if (seconds) setReviewSolveTime({platform, reference, seconds});
}

// ── 이벤트 배선 ── 마크업에 인라인 onclick 을 두지 않고 여기서 모아 건다.
document
  .getElementById('pm-close-btn')
  .addEventListener('click', closeProblemModal);
document.getElementById('pm-run-btn').addEventListener('click', runSamples);
document
  .getElementById('pm-review-btn')
  .addEventListener('click', proceedToReview);
document
  .getElementById('pm-custom-add-btn')
  .addEventListener('click', addCustomCase);
// 언어를 바꾸면 손대지 않은 스텁을 그 언어의 스텁으로 바꾼다.
document
  .getElementById('pm-language')
  .addEventListener('change', fillCodeSnippet);

// 커스텀 예제는 동적으로 늘어나므로 컨테이너에서 위임한다.
document.getElementById('pm-custom-cases').addEventListener('click', event => {
  const id = event.target.dataset?.removeCase;
  if (id) removeCustomCase(id);
});

// ── 분할 손잡이 ── 비율(%)은 localStorage 에 남는다.
// 끌기 범위는 CSS clamp() 와 같은 토큰(tokens.css 의 --pm-*)에서 읽는다 — 두 곳에 숫자를 따로 두지 않는다.
const problemModalBody = document.querySelector('#problem-modal .pm-body');
const readProblemModalPixels = name => readCssPixels(problemModalBody, name);
attachPaneSplitter({
  handle: document.getElementById('pm-split-v'),
  container: problemModalBody,
  orientation: 'vertical',
  cssVariable: '--split-left',
  storageKey: 'viewer:split:v1:left',
  defaultPercent: 50,
  minPixels: readProblemModalPixels('--pm-left-min'),
  minRemainingPixels:
    readProblemModalPixels('--pm-right-min') +
    readProblemModalPixels('--pm-split-w'),
  handleResize: refreshViewerEditor,
});
attachPaneSplitter({
  handle: document.getElementById('pm-split-h'),
  container: document.querySelector('#problem-modal .pm-right'),
  orientation: 'horizontal',
  cssVariable: '--pm-editor-h',
  storageKey: 'viewer:split:v1:editor',
  defaultPercent: 70,
  minPixels: readProblemModalPixels('--pm-top-min'),
  minRemainingPixels:
    readProblemModalPixels('--pm-bottom-min') +
    readProblemModalPixels('--pm-split-w') +
    readProblemModalPixels('--h-viewer-actions'),
  handleResize: refreshViewerEditor,
});
// Esc·포커스 트랩·초기 포커스는 공통 모듈이 담당한다. Esc 리스너는 모달 루트에 걸려야
// 한다 — document 레벨이면 위에 열린 찾기 창과 함께 닫힌다.
// 이 모달은 코드 에디터를 담고 있어 Esc 로 닫지 않는다 — 닫기는 ✕ 버튼이다(전체 화면이라 바깥이 없다).
registerModal('problem-modal', closeProblemModal, {
  initialFocus: '#pm-title',
  escapeCloses: false,
});
