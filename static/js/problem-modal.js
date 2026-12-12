function outputMatches(actual, expected) {
  if (actual === expected) return true;
  const aLines = actual.split('\n');
  const eLines = expected.split('\n');
  if (aLines.length !== eLines.length) return false;
  return aLines.every((a, i) => {
    const e = eLines[i];
    if (a.trimEnd() === e.trimEnd()) return true;
    const dec = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
    const at = a.trim(),
      et = e.trim();
    return (
      dec.test(at) &&
      dec.test(et) &&
      Math.abs(parseFloat(at) - parseFloat(et)) < 1e-6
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
function bindProblemClicks(rootEl) {
  rootEl.querySelectorAll('.is-clickable').forEach(el => {
    // 마우스뿐 아니라 키보드로도 열 수 있어야 한다 — div 라 기본 동작이 없다.
    makeRowActivatable(el, () => {
      openProblemModal(
        el.dataset.platform,
        el.dataset.ref,
        el.dataset.title,
        el.dataset.tier
      );
    });
  });
}

// 예제 실행 영역(실행 버튼·결과·커스텀 예제). samples 가 있는 응답에서만 보인다.
function setSampleUiVisible(visible) {
  for (const sel of [
    '#pm-run-btn',
    '#pm-test-results',
    '#problem-modal .pm-custom-section',
    '#pm-split-h',
    '#pm-pane-results',
  ]) {
    document.querySelector(sel).classList.toggle('hidden', !visible);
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
  const reviewBtn = document.getElementById('pm-review-btn');
  if (allPassed) {
    reviewBtn.textContent = '코드 리뷰 진행';
    reviewBtn.title = '';
  } else {
    reviewBtn.textContent = '예제 실패 — 그래도 리뷰 진행';
    reviewBtn.title =
      '일부 예제가 통과되지 않았습니다. 다중 정답 문제라면 진행해도 됩니다.';
  }
}

// 본문이 HTML 한 덩어리로 오는 응답(LeetCode). 서버가 번역한 HTML 을 정화해 그린다.
function renderHtmlStatement(data) {
  if (!data.content_html_ko) {
    return '<div class="alert alert-info">유료(Premium) 문제라 본문을 가져올 수 없습니다. 문제 링크에서 확인하세요.</div>';
  }
  const notice = data.translated
    ? ''
    : '<p class="hint">번역에 실패해 원문을 표시합니다.</p>';
  return `${notice}<div class="pm-section-card pm-html">${sanitizeHtml(data.content_html_ko)}</div>`;
}

let _currentProblem = null;

// 선택 언어의 기본 코드(LeetCode 공식 스텁)를 에디터에 채운다. 사용자가 쓴 코드는
// 덮지 않는다 — 비어 있거나, 직전에 이 함수가 채운 스텁 그대로일 때만 바꾼다. 문제 응답과 임시
// 저장본 조회가 둘 다 끝난 뒤에만 동작한다(임시 저장본이 스텁보다 우선이다).
function fillCodeSnippet() {
  const p = _currentProblem;
  if (!p || !p.snippets || !p.draftChecked) return;
  const current = window.getEditorValue('pm-code');
  if (current.trim() && current !== p.appliedSnippet) return;
  const snippet =
    p.snippets[document.getElementById('pm-language').value] || '';
  window.setEditorValue('pm-code', snippet);
  // setEditorValue 는 들여쓰기를 바꾸므로 비교 기준은 에디터에서 다시 읽는다.
  p.appliedSnippet = window.getEditorValue('pm-code');
  // 손대지 않은 스텁은 빈 코드로 취급한다 — 임시 저장하지 않고, 지운 저장본은 지워진다.
  window.setDraftBlank('pm-code', p.appliedSnippet);
}

// 예제 실행 세대. 실행 중 모달을 닫거나 다른 문제를 열면 결과 노드가 사라지므로,
// 진행 중인 루프가 자기 세대가 지났는지 확인해 멈춘다.
let _runToken = 0;

function resetRunButton() {
  const btn = document.getElementById('pm-run-btn');
  if (!btn) return;
  btn.disabled = false;
  btn.textContent = '예제 실행';
  const submitBtn = document.getElementById('pm-submit-btn');
  submitBtn.disabled = false;
  submitBtn.textContent = 'LeetCode 에 제출';
}

// CodeMirror 는 자기 컨테이너 크기 변화를 감지하지 않는다 — 패널 크기가 바뀌면 직접 refresh 한다.
// refresh 는 change 를 내지 않아 임시 저장(draft.js)에 잡히지 않는다.
function refreshViewerEditor() {
  setTimeout(() => window.cmEditors['pm-code']?.refresh(), 0);
}

async function openProblemModal(platform, ref, title, tierName) {
  const spec = platformSpec(platform);
  // snippets 는 응답이 오면 언어 → 기본 코드 사전이 된다(없는 플랫폼은 빈 사전). draftChecked 는
  // 임시 저장본 조회가 끝나면 선다. appliedSnippet 은 fillCodeSnippet 이 마지막에 채운 값이다.
  const problem = {
    platform,
    ref,
    title,
    samples: [],
    judge: null,
    snippets: null,
    draftChecked: false,
    appliedSnippet: undefined,
  };
  _currentProblem = problem;
  // 질문 대화는 문제마다 새로 시작한다(problem-ask.js).
  resetProblemAsk(problem);

  const modal = document.getElementById('problem-modal');
  modal.classList.remove('hidden');
  document.getElementById('pm-title').textContent = `${ref}. ${title}`;
  document.getElementById('pm-difficulty').className =
    `tier-badge ${spec.viewerBadgeClass(tierName)}`;
  document.getElementById('pm-difficulty').textContent = tierName;
  document.getElementById('pm-meta').textContent = '';
  document.getElementById('pm-link').innerHTML = '';
  document.getElementById('pm-loading').classList.remove('hidden');
  document.getElementById('pm-loading').innerHTML =
    '<span class="spinner"></span> 문제 불러오는 중...';
  document.getElementById('pm-statement').classList.add('hidden');
  document.getElementById('pm-statement').innerHTML = '';
  document.getElementById('pm-test-results').innerHTML = '';
  document.getElementById('pm-custom-cases').innerHTML = '';
  _customCaseCount = 0;
  // 진행 중인 예제 실행을 무효화하고 버튼을 되돌린다.
  _runToken++;
  resetRunButton();
  // 응답을 받기 전에는 예제 실행 영역을 숨긴다 — 예제가 없는 플랫폼에서 버튼이 잠깐 보였다 사라진다.
  setSampleUiVisible(false);
  document.getElementById('pm-submit-btn').classList.add('hidden');
  setReviewOutcome(true);
  window.setEditorValue('pm-code', '');
  // 임시 저장 키는 문제마다 다르다. bindDraft 는 에디터를 비운 뒤에 부른다.
  // 조회가 끝난 뒤에야 기본 코드를 채울 수 있다 — 먼저 채우면 저장본 복원이 "이미 내용 있음"으로 막힌다.
  window.bindDraft('pm-code', `${platform}:${ref}`).then(() => {
    if (_currentProblem !== problem) return;
    problem.draftChecked = true;
    fillCodeSnippet();
  });

  try {
    const data = await fetchJsonOk(
      spec.viewerUrl(ref),
      undefined,
      '문제 로딩 실패'
    );

    // 응답이 아직 유효한지 확인한다 — /api/problem/cf 는 수 초~십수 초라, 늦은 응답이
    // 나중에 연 문제의 본문·samples·sections 를 덮는다.
    if (_currentProblem?.ref !== ref) return;

    // 예제는 CF·백준(stdin/stdout, 이 앱의 실행기)과 LeetCode(judge: 'leetcode', LeetCode 채점기)에 있다.
    // 없는 응답은 실행 영역을 숨긴 채 둔다. 제출 버튼은 채점기가 있는 플랫폼에만 보인다.
    const hasSamples = Array.isArray(data.samples);
    _currentProblem.samples = hasSamples ? data.samples : [];
    _currentProblem.judge = data.judge || null;
    // sections 는 GitHub push 의 README 본문이 된다(review.js). LeetCode 는 본문이 HTML 한 덩어리라
    // 서버가 텍스트판(statement_text_ko)을 따로 준다 — 없으면 push 서버가 영문 원문을 긁어 넣는다.
    _currentProblem.sections =
      data.statement_sections_ko ||
      (data.statement_text_ko ? {statement: data.statement_text_ko} : {});
    _currentProblem.snippets = data.code_snippets || {};
    setSampleUiVisible(hasSamples);
    document
      .getElementById('pm-submit-btn')
      .classList.toggle('hidden', _currentProblem.judge !== 'leetcode');

    // SQL 언어는 SQL 을 받는 플랫폼에서만 고를 수 있고, Database 문제면 기본값이다.
    const langSel = document.getElementById('pm-language');
    const sqlValues = APP_META.run_languages
      .filter(l => l.sql_only)
      .map(l => l.value);
    for (const option of langSel.options) {
      if (sqlValues.includes(option.value)) option.hidden = !spec.sqlViewer;
    }
    if (data.category === 'Database') langSel.value = sqlValues[0];
    else if (sqlValues.includes(langSel.value))
      langSel.value = APP_META.run_languages.find(l => !l.sql_only).value;
    // editor.js 가 CodeMirror 모드를 바꾸고, 아래 change 리스너가 기본 코드를 채운다.
    langSel.dispatchEvent(new Event('change'));

    // 식별자가 slug 인 플랫폼은 응답의 번호(problem_id)를 제목에 쓴다. CF 응답에는 없어 ref 그대로다.
    document.getElementById('pm-title').textContent =
      `${data.problem_id ?? ref}. ${data.title}`;
    _currentProblem.title = data.title;
    const pUrl = problemUrl({
      platform,
      problem_ref: ref,
      problem_url: data.url,
    });
    document.getElementById('pm-link').innerHTML =
      `<a href="${escapeHtml(pUrl)}" target="_blank" rel="noopener noreferrer">문제 링크 열기</a>`;
    document.getElementById('pm-loading').classList.add('hidden');

    const stmtEl = document.getElementById('pm-statement');
    if (!data.statement_sections_ko) {
      document.getElementById('pm-meta').textContent = [
        data.difficulty,
        data.category,
      ]
        .filter(Boolean)
        .join(' · ');
      stmtEl.innerHTML = renderHtmlStatement(data);
      stmtEl.classList.remove('hidden');
      showProblemAsk();
      return;
    }
    document.getElementById('pm-meta').textContent =
      `${data.time_limit} · ${data.memory_limit}`;

    const samplesHtml = data.samples
      .map(
        (s, i) => `
      <div class="pm-sample">
        <div class="pm-sample-title">예제 입력 ${i + 1}</div>
        <pre class="pm-pre">${escapeHtml(s.input)}</pre>
        <div class="pm-sample-title">예제 출력 ${i + 1}</div>
        <pre class="pm-pre">${escapeHtml(s.output)}</pre>
      </div>`
      )
      .join('');

    // 백준은 섹션이 원문 HTML 로 온다(statement_sections_html) — 정화해 그대로 그린다.
    // CF 는 번역 텍스트(statement_sections_ko)라 이스케이프하고 수식 구간만 살린다.
    const htmlSections = data.statement_sections_html;
    const sections = htmlSections || data.statement_sections_ko || {};
    const sectionDefs = [
      {key: 'statement', label: '문제'},
      {key: 'input', label: '입력'},
      {key: 'output', label: '출력'},
      {key: 'limit', label: '제한'},
      {key: 'note', label: '노트'},
      {key: 'hint', label: '힌트'},
    ];
    const sectionsHtml = sectionDefs
      .filter(({key}) => sections[key])
      .map(({key, label}) => {
        if (htmlSections) {
          return `
        <div class="pm-section-card">
          <h3>${label}</h3>
          <div class="pm-html">${sanitizeHtml(sections[key])}</div>
        </div>`;
        }
        const parts = sections[key].split(/(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)/);
        const escaped = parts
          .map((part, i) => {
            // 수식 구간도 escape 한다 — KaTeX 는 엔티티가 디코딩된 DOM 텍스트를 읽으므로
            // 렌더링에는 영향이 없고, 본문을 통한 스크립트 주입을 막는다.
            if (i % 2 === 1) return escapeHtml(part);
            let text = part;
            if (i > 0) text = text.replace(/^\n+/, '');
            if (i < parts.length - 1) text = text.replace(/\n+$/, '');
            return restoreFormulaImages(
              escapeHtml(text).replace(/\n/g, '<br>')
            );
          })
          .join('');
        return `
        <div class="pm-section-card">
          <h3>${label}</h3>
          <div class="pm-text">${escaped}</div>
        </div>`;
      })
      .join('');

    stmtEl.innerHTML = sectionsHtml + samplesHtml;
    // 본문 링크는 새 탭으로 연다 — 같은 탭으로 이동하면 앱이 닫힌다.
    stmtEl.querySelectorAll('.pm-html a[href]').forEach(a => {
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
    });
    stmtEl.classList.remove('hidden');
    showProblemAsk();
    if (typeof renderMathInElement !== 'undefined') {
      const delimiters = [
        {left: '$$', right: '$$', display: true},
        {left: '$', right: '$', display: false},
      ];
      // 백준 본문은 MathJax 구분자 \[…\]·\(…\) 도 쓴다.
      if (htmlSections) {
        delimiters.push(
          {left: '\\[', right: '\\]', display: true},
          {left: '\\(', right: '\\)', display: false}
        );
      }
      renderMathInElement(stmtEl, {delimiters, throwOnError: false});
    }
  } catch (e) {
    // 성공 경로와 같은 세대 가드 — 없으면 늦게 도착한 실패가 다른 모달에 그려진다.
    if (_currentProblem?.ref !== ref) return;
    document.getElementById('pm-loading').innerHTML =
      `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
  }
}

function closeProblemModal() {
  document.getElementById('problem-modal').classList.add('hidden');
  // unbindDraft 는 대기 중인 임시 저장을 먼저 보낸다.
  window.unbindDraft('pm-code');
  // 진행 중인 예제 실행이 사라진 노드를 건드리지 않게 세대를 넘긴다.
  _runToken++;
  resetRunButton();
}

let _customCaseCount = 0;

function addCustomCase() {
  const id = ++_customCaseCount;
  const el = document.createElement('div');
  el.className = 'pm-custom-case';
  el.id = `pm-custom-${id}`;
  // LeetCode 는 stdin 이 아니라 함수 인자(한 줄씩)고, 기대 출력은 채점기가 정답 코드로 계산해
  // 주므로 입력 칸만 둔다.
  const isJudge = _currentProblem?.judge === 'leetcode';
  const outputField = isJudge
    ? ''
    : `
      <div>
        <label for="pm-custom-output-${id}">기대 출력</label>
        <textarea id="pm-custom-output-${id}" placeholder="기대 출력값을 입력하세요"></textarea>
      </div>`;
  const inputHint = isJudge
    ? '인자당 한 줄. 예)\n[2,7,11,15]\n9'
    : '입력값을 입력하세요';
  el.innerHTML = `
    <div class="pm-custom-case-row">
      <div>
        <label for="pm-custom-input-${id}">입력</label>
        <textarea id="pm-custom-input-${id}" placeholder="${inputHint}"></textarea>
      </div>${outputField}
    </div>
    <div class="pm-custom-case-footer">
      <button class="pm-custom-delete-btn" data-remove-case="${id}">삭제</button>
    </div>`;
  document.getElementById('pm-custom-cases').appendChild(el);
}

function removeCustomCase(id) {
  document.getElementById(`pm-custom-${id}`)?.remove();
  // 삭제 버튼이 포커스를 가진 채 사라진다. 노드 제거는 focusout 을 발화시키지 않아
  // modal-a11y 가 잡지 못하므로 여기서 직접 회수한다.
  recoverModalFocus(document.getElementById('problem-modal'));
}

function getCustomCases() {
  return [...document.querySelectorAll('.pm-custom-case')].map(el => {
    const id = el.id.match(/pm-custom-(\d+)/)[1];
    return {
      input: document.getElementById(`pm-custom-input-${id}`)?.value ?? '',
      output: document.getElementById(`pm-custom-output-${id}`)?.value ?? '',
    };
  });
}

// 실행기 응답 → 판정. exit_code -1 은 실행기의 시간 초과·실행 환경 없음 응답(stderr 가 `[…]` 마커로 시작한다,
// executor/runner.py)이기도 하고 SIGHUP 으로 죽은 프로그램의 returncode(-시그널 번호)이기도 하다 — 마커가 있을 때만
// 앞의 둘로 가르고, 그 외 0 이 아니면 프로그램이 비정상 종료한 것이다(stage 가 'compile' 이면 g++ 가 실패한 것).
const SAMPLE_VERDICT_LABELS = {
  pass: '통과',
  mismatch: '출력 불일치',
  runtime: '런타임 오류',
  compile: '컴파일 오류',
  timeout: '시간 초과',
  unavailable: '실행 불가',
};

function sampleVerdict(result, matched) {
  const stderr = result.stderr || '';
  if (result.exit_code === -1) {
    if (
      stderr.startsWith('[시간 초과') ||
      stderr.startsWith('[컴파일 시간 초과')
    )
      return 'timeout';
    if (
      stderr.startsWith('[Python 실행 환경을 찾을 수 없습니다]') ||
      stderr.startsWith('[g++ 컴파일러를 찾을 수 없습니다]')
    )
      return 'unavailable';
  }
  if (result.exit_code !== 0)
    return result.stage === 'compile' ? 'compile' : 'runtime';
  return matched ? 'pass' : 'mismatch';
}

// 케이스 하나의 결과 마크업. stderr 는 stdout 유무와 무관하게 자기 블록에 보인다 — 통과했으면 접혀 있고
// (경고·디버그 출력일 뿐이다), 아니면 열려 있다. 부분 출력은 '실제 출력' 에 그대로 남는다.
function renderSampleResult(sample, label, result) {
  const actual = (result.stdout || '').trimEnd();
  const expected = sample.output.trimEnd();
  const verdict = sampleVerdict(result, outputMatches(actual, expected));
  const passed = verdict === 'pass';
  const exitHtml =
    result.exit_code !== 0
      ? `<span class="tc-exit">exit ${result.exit_code}</span>`
      : '';
  const detailHtml = passed
    ? ''
    : `
      <div class="tc-detail">
        <div><b>입력</b><pre>${escapeHtml(sample.input)}</pre></div>
        <div><b>예상 출력</b><pre>${escapeHtml(expected)}</pre></div>
        <div><b>실제 출력</b><pre>${escapeHtml(actual || '(없음)')}</pre></div>
      </div>`;
  const stderrHtml = result.stderr
    ? `
      <details class="tc-stderr"${passed ? '' : ' open'}>
        <summary>오류 출력 (stderr)</summary>
        <pre>${escapeHtml(result.stderr)}</pre>
      </details>`
    : '';
  const html = `
      <div class="test-case ${passed ? 'pass' : 'fail'}" data-verdict="${verdict}" data-exit-code="${result.exit_code}">
        <span class="tc-badge">${SAMPLE_VERDICT_LABELS[verdict]}</span>${label}
        <span class="tc-time">${result.time_ms}ms</span>${exitHtml}
        ${detailHtml}${stderrHtml}
      </div>`;
  return {passed, html};
}

async function runSamples() {
  const builtinSamples = _currentProblem?.samples || [];
  const customCases = getCustomCases();
  const allCases = [
    ...builtinSamples.map(s => ({...s, isCustom: false})),
    ...customCases.map(s => ({
      input: s.input,
      output: s.output,
      isCustom: true,
    })),
  ];

  const code = window.getEditorValue('pm-code').trim();
  const resultsEl = document.getElementById('pm-test-results');

  if (!code) {
    resultsEl.innerHTML =
      '<div class="alert alert-info">코드를 먼저 작성해주세요.</div>';
    return;
  }
  if (!allCases.length) {
    resultsEl.innerHTML =
      '<div class="alert alert-info">예제 데이터가 없습니다.</div>';
    return;
  }

  const language = document.getElementById('pm-language').value;
  // LeetCode 는 이 앱의 실행기가 아니라 LeetCode 채점기가 한 번에 전부 돌린다(leetcode-judge.js).
  if (_currentProblem?.judge === 'leetcode') {
    return runLeetcodeSamples(allCases, code, language);
  }
  const btn = document.getElementById('pm-run-btn');

  btn.disabled = true;
  btn.textContent = '실행 중...';
  resultsEl.innerHTML = '';
  setReviewOutcome(true);

  let allPassed = true;
  // 이 실행이 아직 유효한지 판단하는 세대 토큰. 실행 중(케이스당 최대 5초) 모달을 닫고
  // 다른 문제를 열면 결과 노드가 사라지므로, 갈렸으면 루프를 멈춘다.
  const runToken = ++_runToken;

  try {
    for (let i = 0; i < allCases.length; i++) {
      if (runToken !== _runToken) return;
      const sample = allCases[i];
      const tcId = `tc-${i}`;
      const label = sample.isCustom
        ? `커스텀 ${i - builtinSamples.length + 1}`
        : `테스트 ${i + 1}`;
      resultsEl.insertAdjacentHTML(
        'beforeend',
        `<div class="test-case pending" id="${tcId}"><span class="spinner spinner-sm"></span> ${label} 실행 중...</div>`
      );

      let html;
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
              timeout_sec: 5,
            }),
          },
          '실행 실패'
        );

        const rendered = renderSampleResult(sample, label, result);
        if (!rendered.passed) allPassed = false;
        html = rendered.html;
      } catch (e) {
        allPassed = false;
        html = `<div class="test-case fail"><span class="tc-badge">실패</span>${label} — 오류: ${escapeHtml(e.message)}</div>`;
      }

      if (runToken !== _runToken) return;
      // 노드가 사라졌을 수 있다. 확인 없이 쓰면 TypeError 가 함수를 탈출해
      // 아래 버튼 복원에 도달하지 못하고 버튼이 진행 중 상태로 고착된다.
      const cell = document.getElementById(tcId);
      if (cell) cell.outerHTML = html;
    }
  } finally {
    // 내 세대일 때만 되돌린다 — 무효화된 옛 실행의 늦은 응답이 진행 중인 실행의 버튼을
    // 활성으로 만들면 안 된다.
    if (runToken === _runToken) resetRunButton();
  }

  setReviewOutcome(allPassed);
}

// 뷰어의 코드를 리뷰 폼으로 넘긴다. 폼 채우기·탭 전환·#code-language 의 change 발생은
// 전부 fillReviewForm 이 담당한다.
function proceedToReview() {
  if (!_currentProblem) return;
  // fillReviewForm 진입점 넷이 같은 규약을 따른다 — 여기만 확인을 건너뛰어
  // 메인 에디터에 작성 중이던 코드가 무경고로 날아간다.
  if (!confirmEditorOverwrite()) return;
  closeProblemModal();
  fillReviewForm({
    platform: _currentProblem.platform,
    problem_ref: _currentProblem.ref,
    code: window.getEditorValue('pm-code'),
    // 뷰어 언어 값(python3) → 리뷰 폼의 언어 값(Python 3).
    language: APP_META.run_languages.find(
      l => l.value === document.getElementById('pm-language').value
    )?.review_language,
  });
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
document.getElementById('pm-custom-cases').addEventListener('click', e => {
  const id = e.target.dataset?.removeCase;
  if (id) removeCustomCase(id);
});

// ── 분할 손잡이 ── 비율(%)은 localStorage 에 남는다.
// 끌기 범위는 CSS clamp() 와 같은 토큰(tokens.css 의 --pm-*, 오른쪽 열 gap 은 surfaces.css 의 --pm-right-gap)에서
// 읽는다 — 두 곳에 숫자를 따로 두지 않는다.
const _pmBody = document.querySelector('#problem-modal .pm-body');
const _pmPx = name => cssPx(_pmBody, name);
attachPaneSplitter({
  handle: document.getElementById('pm-split-v'),
  container: _pmBody,
  orientation: 'vertical',
  cssVar: '--pm-left-w',
  storageKey: 'viewer:split:v1:left',
  defaultPct: 50,
  minPx: _pmPx('--pm-left-min'),
  minRemainingPx: _pmPx('--pm-right-min') + _pmPx('--pm-split-w'),
  onResize: refreshViewerEditor,
});
attachPaneSplitter({
  handle: document.getElementById('pm-split-h'),
  container: document.querySelector('#problem-modal .pm-right'),
  orientation: 'horizontal',
  cssVar: '--pm-editor-h',
  storageKey: 'viewer:split:v1:editor',
  defaultPct: 55,
  minPx: _pmPx('--pm-top-min'),
  minRemainingPx:
    _pmPx('--pm-bottom-min') +
    _pmPx('--pm-split-w') +
    2 * _pmPx('--pm-right-gap'),
  onResize: refreshViewerEditor,
});
// Esc·포커스 트랩·초기 포커스는 공통 모듈이 담당한다. Esc 리스너는 모달 루트에 걸려야
// 한다 — document 레벨이면 위에 열린 ⌘K 팔레트와 함께 닫힌다.
// 이 모달은 코드 에디터를 담고 있어 Esc 로 닫지 않는다 — 닫기는 ✕ 버튼이다(전체 화면이라 바깥이 없다).
registerModal('problem-modal', closeProblemModal, {
  initial: '#pm-close-btn',
  escapeCloses: false,
});
