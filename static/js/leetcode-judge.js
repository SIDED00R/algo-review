// LeetCode 채점기 경로 — 뷰어의 예제 실행(/api/leetcode/run)과 제출(/api/leetcode/submit). problem-modal.js 의
// currentProblem·setReviewOutcome, viewer-samples.js 의 currentRunToken·resetRunButton·showRunSummary 를 쓴다.
// 예제는 CF 처럼 케이스마다 요청하지 않고 한 번에 보낸다 — 채점기가 케이스별 결과를 준다.

function formatLeetcodeCaseLabel(index, builtinCount) {
  return index < builtinCount
    ? `예제 ${index + 1}`
    : `직접 입력 ${index - builtinCount + 1}`;
}

/** 예제 실행 결과 HTML. 앞의 builtinCount 개가 예제이고 나머지는 직접 입력이다. */
function renderLeetcodeRun(result, builtinCount) {
  if (!result.run_success) {
    // 컴파일 오류·런타임 오류는 케이스별 결과가 없다 — 상태와 오류 원문만 보인다.
    return `
      <div class="test-case fail">
        <span class="tc-badge">${escapeHtml(result.status_message || '실패')}</span>
        <div class="tc-detail"><pre>${escapeHtml(result.error || '(상세 없음)')}</pre></div>
      </div>`;
  }
  const cases = result.cases
    .map((testCase, i) => {
      const inputHtml = testCase.passed
        ? ''
        : `<div><b>입력</b><pre>${escapeHtml(testCase.input)}</pre></div>`;
      const detail = `
      <div class="tc-detail">
        ${inputHtml}
        <div><b>내 출력</b><pre>${escapeHtml(testCase.actual || '(없음)')}</pre></div>
        <div><b>정답</b><pre>${escapeHtml(testCase.expected)}</pre></div>
      </div>`;
      return `
      <div class="test-case ${testCase.passed ? 'pass' : 'fail'}">
        <span class="tc-badge">${testCase.passed ? '통과' : '실패'}</span>${formatLeetcodeCaseLabel(i, builtinCount)}
        ${detail}
      </div>`;
    })
    .join('');
  const runtime = result.runtime
    ? `<p class="hint">LeetCode 채점기에서 ${escapeHtml(result.runtime)}</p>`
    : '';
  return cases + runtime;
}

// 예제 실행·제출이 같이 쓰는 시작 상태 — 두 버튼을 잠그고 진행 문구를 띄운다.
function startLeetcodeRequest(activeButton, activeLabel, pendingText) {
  activeButton.disabled = true;
  activeButton.textContent = activeLabel;
  // 반대편 버튼도 잠근다 — 진행 중에 누르면 세대 토큰이 바뀌어 먼저 보낸 요청의 결과가 버려진다.
  document.getElementById('pm-run-btn').disabled = true;
  document.getElementById('pm-submit-btn').disabled = true;
  document.getElementById('pm-test-results').innerHTML =
    `<div class="test-case pending"><span class="spinner spinner-sm"></span> ${pendingText}</div>`;
  showRunSummary(0, 0);
  setReviewOutcome(true);
}

function buildLeetcodeErrorHtml(message) {
  return `<div class="test-case fail"><span class="tc-badge">실패</span>${escapeHtml(message)}</div>`;
}

/** 예제 실행 결과와 통과 개수를 그리고, 전부 통과했는지에 맞춰 리뷰 버튼 문구를 바꾼다. */
function showLeetcodeRun(result, builtinCount) {
  document.getElementById('pm-test-results').innerHTML = renderLeetcodeRun(
    result,
    builtinCount
  );
  if (result.run_success) {
    showRunSummary(
      result.cases.filter(testCase => testCase.passed).length,
      result.cases.length
    );
  }
  setReviewOutcome(
    result.run_success && result.cases.every(testCase => testCase.passed)
  );
}

/** 케이스를 한 요청으로 채점하고 결과와 리뷰 버튼 문구를 바꾼다. */
async function runLeetcodeSamples(allCases, code, language) {
  const resultsElement = document.getElementById('pm-test-results');
  const builtinCount = allCases.filter(testCase => !testCase.isCustom).length;
  startLeetcodeRequest(
    document.getElementById('pm-run-btn'),
    '실행 중...',
    'LeetCode 채점기에서 실행 중...'
  );

  // 요청 중 모달을 닫거나 다른 문제를 열면 세대가 바뀐다 — 늦은 응답을 그리지 않는다.
  const runToken = ++currentRunToken;
  let result;
  try {
    result = await postJson(
      '/api/leetcode/run',
      {
        problem_reference: currentProblem.reference,
        language,
        code,
        cases: allCases.map(testCase => testCase.input),
      },
      '예제 실행 실패'
    );
  } catch (e) {
    if (runToken !== currentRunToken) return;
    resultsElement.innerHTML = buildLeetcodeErrorHtml(e.message);
    setReviewOutcome(false);
    return;
  } finally {
    if (runToken === currentRunToken) resetRunButton();
  }
  if (runToken !== currentRunToken) return;
  showLeetcodeRun(result, builtinCount);
}

function renderLeetcodeSubmit(result) {
  const link = `<a href="${escapeHtml(result.url)}" target="_blank" rel="noopener noreferrer">제출 기록 보기</a>`;
  const score =
    result.testcase_count !== undefined && result.testcase_count !== null
      ? escapeHtml(
          `${result.correct_count ?? 0}/${result.testcase_count} 케이스`
        )
      : '';
  const performanceText = [result.runtime, result.memory]
    .filter(Boolean)
    .map(escapeHtml)
    .join(', ');
  if (result.accepted) {
    return `
      <div class="test-case pass">
        <span class="tc-badge">Accepted</span>${score}
        <span class="tc-time">${performanceText}</span> ${link}
      </div>`;
  }
  // 오답이면 첫 실패 케이스, 오류면 오류 원문.
  const detail = result.error
    ? `<pre>${escapeHtml(result.error)}</pre>`
    : `
    <div><b>입력</b><pre>${escapeHtml(result.last_testcase || '(없음)')}</pre></div>
    <div><b>내 출력</b><pre>${escapeHtml(result.code_output || '(없음)')}</pre></div>
    <div><b>정답</b><pre>${escapeHtml(result.expected_output || '(없음)')}</pre></div>`;
  return `
    <div class="test-case fail">
      <span class="tc-badge">${escapeHtml(result.status_message || '실패')}</span>${score} ${link}
      <div class="tc-detail">${detail}</div>
    </div>`;
}

async function submitToLeetcode() {
  if (currentProblem?.judge !== 'leetcode') return;
  const raw = window.getEditorValue('pm-code');
  const code = raw.trim();
  const resultsElement = document.getElementById('pm-test-results');
  // 손대지 않은 기본 코드 스텁도 막는다. 예제 실행은 막지 않는다.
  if (!code || raw === currentProblem.appliedSnippet) {
    showRunSummary(0, 0);
    resultsElement.innerHTML =
      '<div class="alert">코드를 먼저 써 주세요.</div>';
    return;
  }
  const language = document.getElementById('pm-language').value;
  // 제출 판정이 예제 판정을 대신한다 — 앞선 예제 실패 문구를 Accepted 가 지운다.
  startLeetcodeRequest(
    document.getElementById('pm-submit-btn'),
    '제출 중...',
    'LeetCode에 제출하는 중...'
  );

  const runToken = ++currentRunToken;
  let result;
  try {
    result = await postJson(
      '/api/leetcode/submit',
      {problem_reference: currentProblem.reference, language, code},
      '제출 실패'
    );
  } catch (e) {
    if (runToken !== currentRunToken) return;
    resultsElement.innerHTML = buildLeetcodeErrorHtml(e.message);
    return;
  } finally {
    if (runToken === currentRunToken) resetRunButton();
  }
  if (runToken !== currentRunToken) return;
  resultsElement.innerHTML = renderLeetcodeSubmit(result);
  setReviewOutcome(result.accepted);
}

document
  .getElementById('pm-submit-btn')
  .addEventListener('click', submitToLeetcode);
