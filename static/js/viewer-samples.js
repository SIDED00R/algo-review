// 문제 풀이 창의 예제 실행 — 문제의 예제와 직접 입력을 차례로 돌려 정답과 견준다.
// problem-modal.js 의 currentProblem·setReviewOutcome 을 쓴다. LeetCode 문제는 leetcode-judge.js 로 넘긴다.
const SAMPLE_VERDICT_LABELS = {
  pass: '통과',
  mismatch: '출력 불일치',
  runtime: '런타임 오류',
  compile: '컴파일 오류',
  timeout: '시간 초과',
  unavailable: '실행 불가',
};

// 예제 실행 세대. 창을 닫거나 다른 문제를 열면 올라가고, 진행 중인 루프는 자기 세대가 지났으면 멈춘다.
// 멈추지 않으면 앞 문제의 결과가 다음 문제의 결과 칸에 붙는다.
let currentRunToken = 0;

let customCaseSequence = 0;

function isSameOutput(actual, expected) {
  if (actual === expected) return true;
  const actualLines = actual.split('\n');
  const expectedLines = expected.split('\n');
  if (actualLines.length !== expectedLines.length) return false;
  return actualLines.every((actualLine, i) => {
    const expectedLine = expectedLines[i];
    if (actualLine.trimEnd() === expectedLine.trimEnd()) return true;
    const decimalPattern = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
    const actualText = actualLine.trim();
    const expectedText = expectedLine.trim();
    // 정수를 parseFloat 로 읽으면 2^53 을 넘는 이웃한 두 수가 같아진다.
    const integerPattern = /^[+-]?\d+$/;
    if (integerPattern.test(actualText) && integerPattern.test(expectedText)) {
      return BigInt(actualText) === BigInt(expectedText);
    }
    return (
      decimalPattern.test(actualText) &&
      decimalPattern.test(expectedText) &&
      Math.abs(parseFloat(actualText) - parseFloat(expectedText)) < 1e-6
    );
  });
}

function resetRunButton() {
  const runButton = document.getElementById('pm-run-btn');
  if (!runButton) return;
  runButton.disabled = false;
  runButton.textContent = '예제 실행';
  const submitButton = document.getElementById('pm-submit-btn');
  submitButton.disabled = false;
  submitButton.textContent = 'LeetCode에 제출';
}

/** 진행 중인 예제 실행이 사라진 노드를 건드리지 않게 세대를 넘기고 버튼을 되돌린다. */
function cancelSampleRun() {
  currentRunToken++;
  resetRunButton();
}

/** 앞 문제의 실행 결과와 직접 입력을 지운다. */
function clearSampleResults() {
  document.getElementById('pm-test-results').innerHTML = '';
  showRunSummary(0, 0);
  document.getElementById('pm-custom-cases').innerHTML = '';
  customCaseSequence = 0;
  cancelSampleRun();
}

function addCustomCase() {
  const id = ++customCaseSequence;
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
function getSampleVerdict(result, matched) {
  const errorOutput = result.stderr || '';
  if (result.exit_code === -1) {
    if (
      errorOutput.startsWith('[시간 초과') ||
      errorOutput.startsWith('[컴파일 시간 초과')
    ) {
      return 'timeout';
    }
    if (
      errorOutput.startsWith('[Python 실행 환경을 찾을 수 없습니다]') ||
      errorOutput.startsWith('[g++ 컴파일러를 찾을 수 없습니다]') ||
      errorOutput.startsWith('[Go 컴파일러를 찾을 수 없습니다]') ||
      errorOutput.startsWith('[rustc 컴파일러를 찾을 수 없습니다]')
    ) {
      return 'unavailable';
    }
  }
  if (result.exit_code !== 0) {
    return result.stage === 'compile' ? 'compile' : 'runtime';
  }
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
      <div class="test-case ${passed ? 'pass' : 'fail'}">
        <span class="tc-badge">${SAMPLE_VERDICT_LABELS[verdict]}</span>${label}
        <span class="tc-time">${result.elapsed_milliseconds}ms</span>${exitHtml}
        ${detailHtml}${errorOutputHtml}
      </div>`;
  return {passed, html};
}

/** 버튼 줄의 한 줄 요약 — 몇 개 통과했는지. totalCount 가 0 이면 지운다. */
function showRunSummary(passedCount, totalCount) {
  const summary = document.getElementById('pm-run-summary');
  const isAllPassed = passedCount === totalCount;
  summary.className = isAllPassed ? 'ok' : 'bad';
  const text = isAllPassed
    ? `예제 ${totalCount}개 통과`
    : `예제 ${totalCount}개 중 ${passedCount}개 통과`;
  summary.innerHTML = totalCount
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
  let result;
  try {
    result = await fetchJsonOk(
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
  } catch (e) {
    return {
      passed: false,
      html: `<div class="test-case fail"><span class="tc-badge">실패</span>${label}: ${escapeHtml(e.message)}</div>`,
    };
  }
  return renderSampleResult(sample, label, result);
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
    document.getElementById(caseElementId).outerHTML = rendered.html;
  }
  showRunSummary(passedCount, allCases.length);
  return passedCount === allCases.length;
}

async function runSamples() {
  const allCases = collectRunCases();
  const code = window.getEditorValue('pm-code').trim();
  const resultsElement = document.getElementById('pm-test-results');

  showRunSummary(0, 0);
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
  setReviewOutcome(true);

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

document.getElementById('pm-run-btn').addEventListener('click', runSamples);
document
  .getElementById('pm-custom-add-btn')
  .addEventListener('click', addCustomCase);

// 커스텀 예제는 동적으로 늘어나므로 컨테이너에서 위임한다.
document.getElementById('pm-custom-cases').addEventListener('click', event => {
  const id = event.target.dataset?.removeCase;
  if (id) removeCustomCase(id);
});
