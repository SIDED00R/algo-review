// 코드 리뷰 화면 — 문제와 코드를 골라 리뷰를 받고, 결과를 GitHub 에 올린다. 지난 회차는 review-rounds.js 가 맡는다.
const platformSelect = document.getElementById('problem-platform');
const problemIdInput = document.getElementById('problem-id');
const problemIdHelp = document.getElementById('problem-id-help');
const problemNameElement = document.getElementById('problem-id-name');
const reviewLevelElement = document.getElementById('review-level');
const reviewButton = document.getElementById('review-btn');
const reviewSplit = document.getElementById('review-split');

const CODE_CHANGED_CONFIRM =
  '리뷰를 받은 뒤 코드나 언어가 바뀌었습니다.\n' +
  'README 에는 리뷰받은 코드에 대한 내용이 들어갑니다. 지금 코드로 그대로 올릴까요?\n\n' +
  "취소하고 '리뷰 받기'를 다시 누르면 둘이 맞습니다.";
// '자동 감지' 는 실패할 수 있다 — 어느 패턴에도 맞지 않는 코드는 '' 가 된다.
// 서버가 빈 언어를 400 으로 막으므로 왕복 전에 정확한 이유로 안내한다.
const LANGUAGE_UNKNOWN_MESSAGE =
  '코드에서 언어를 알아내지 못했습니다. 언어를 직접 골라 주세요.';

// 조회 세대 — 번호를 고쳐 쓰는 동안 앞 번호의 늦은 응답을 버린다.
let problemNameToken = 0;

// 문제 풀이 창에서 잰 풀이 시간 {platform, reference, seconds}. 재지 않았으면 null.
let reviewSolveTime = null;

function syncProblemInputUi() {
  const specification = getPlatformSpecification(platformSelect.value);
  problemIdInput.placeholder = specification.placeholder;
  problemIdHelp.textContent = specification.help;
}

syncProblemInputUi();

// ── 입력한 번호의 제목·난이도 ──

const lookUpReviewProblem = debounce(async () => {
  const token = problemNameToken;
  const reference = problemIdInput.value.trim();
  if (!reference) return;
  let problem;
  try {
    problem = await lookupProblem(platformSelect.value, reference);
  } catch (e) {
    if (token !== problemNameToken) return;
    problemNameElement.textContent = e.message;
    problemNameElement.classList.add('hint-bad');
    return;
  }
  if (token !== problemNameToken) return;
  problemNameElement.textContent = problem.title;
  showReviewLevel(problem);
  loadReviewRounds(problem.platform, problem.problem_reference);
}, 600);

function showReviewLevel(problem) {
  reviewLevelElement.innerHTML = buildHexagonHtml(
    problem?.platform || platformSelect.value,
    problem || {},
    'hexagon-sm'
  );
}

/** 플랫폼이나 번호가 바뀌면 앞 문제에 딸린 것(이름·난이도·지난 리뷰·예제 결과·풀이 시간)을 지운다. */
function changeReviewProblem() {
  problemNameToken++;
  problemNameElement.textContent = '';
  problemNameElement.classList.remove('hint-bad');
  showReviewLevel(null);
  clearReviewRounds();
  resetReviewRun();
  setReviewSolveTime(null);
  lookUpReviewProblem();
}

showReviewLevel(null);
platformSelect.addEventListener('change', () => {
  syncProblemInputUi();
  changeReviewProblem();
});
problemIdInput.addEventListener('input', changeReviewProblem);

// ── 문제 풀이 창에서 잰 풀이 시간 ── 리뷰와 함께 기록한다.

function setReviewSolveTime(solveTime) {
  reviewSolveTime = solveTime;
  document
    .getElementById('review-solve-time')
    .classList.toggle('hidden', !solveTime);
  if (!solveTime) return;
  document.getElementById('review-solve-time-text').textContent =
    `풀이 시간 ${formatDuration(solveTime.seconds)}을 리뷰와 함께 기록합니다.`;
}

document
  .getElementById('review-solve-time-remove')
  .addEventListener('click', () => setReviewSolveTime(null));

/** 기록이 끝난 코드의 쓰다 만 저장본과 풀이 시간을 치운다. solveTime 은 요청에 실은 것이다. */
function finishReviewedProblem(code, solveTime) {
  finishReviewDraft(code);
  if (!solveTime) return;
  clearSolveTime(solveTime.platform, solveTime.reference);
  // 기다리는 사이 다른 문제로 바꿨으면 그 문제의 시간은 둔다.
  if (reviewSolveTime === solveTime) setReviewSolveTime(null);
}

// 코드 에디터 + 언어 선택 값.
function readCodeAndLanguage() {
  const code = window.getEditorValue('code-input').trim();
  const languageSelect = document.getElementById('code-language');
  return {
    code,
    language: (languageSelect && languageSelect.value) || detectLanguage(code),
  };
}

// 입력 폼 전체를 현재 값으로 읽어 요청 본문을 만든다.
function readReviewPayload() {
  const platform = platformSelect.value || 'boj';
  const specification = getPlatformSpecification(platform);
  const problemId = problemIdInput.value.trim();
  const problemStatement = document
    .getElementById('problem-statement')
    .value.trim();
  const payload = {
    platform,
    ...readCodeAndLanguage(),
    problem_statement: problemStatement || null,
    solve_seconds: reviewSolveTime?.seconds ?? 0,
  };
  // BOJ 만 정수 problem_id 를 보낸다. 문자열 식별자를 쓰는 플랫폼은 problem_reference 다.
  payload[specification.referenceField] =
    specification.referenceField === 'problem_id'
      ? Number(problemId)
      : problemId;
  return payload;
}

// 보낼 수 없는 입력이면 그 안내 문구, 보낼 수 있으면 ''.
function findReviewInputError(problemId, payload) {
  if (!problemId) return '문제 번호를 입력하세요.';
  if (!payload.code) return '코드를 입력하세요.';
  if (!payload.language) return LANGUAGE_UNKNOWN_MESSAGE;
  return '';
}

async function submitReview() {
  const problemId = problemIdInput.value.trim();
  const result = document.getElementById('review-result');
  const payload = readReviewPayload();
  const solveTime = reviewSolveTime;
  const inputError = findReviewInputError(problemId, payload);
  if (inputError) {
    showError(result, inputError);
    return;
  }

  setLoading(reviewButton, true);
  startPendingReview();
  let data;
  try {
    data = await postJson('/api/review', payload, '리뷰 실패');
  } catch (e) {
    finishPendingReview();
    // LLM 토큰이 없어 리뷰가 안 되는 경우가 있다 — 등록 자체가 막히지 않게 대기 push 경로를 준다.
    showError(result, e.message);
    renderPendingPushFallback(result);
    return;
  } finally {
    setLoading(reviewButton, false);
  }
  finishReviewedProblem(payload.code, solveTime);
  // 기다리는 사이 문제를 바꿨으면 회차 탭은 그 문제의 것이다. 받은 리뷰는 보이기만 하고 탭에는 넣지 않는다.
  const isSameProblem =
    platformSelect.value === payload.platform &&
    problemIdInput.value.trim() === problemId;
  showReceivedReview(result, data, payload, isSameProblem);
  if (isSameProblem) loadReviewRounds(data.platform, data.problem_reference);
}

/** 받은 리뷰를 그리고 기다리는 표시를 끝낸다. 서버에는 이미 저장됐으므로 그리지 못해도 리뷰 실패로 알리지 않는다. */
function showReceivedReview(container, review, reviewed, isSameProblem) {
  try {
    renderReview(container, review, reviewed);
  } catch (e) {
    finishPendingReview();
    showError(
      container,
      '리뷰는 저장했지만 화면에 그리지 못했습니다. 기록에서 볼 수 있습니다.'
    );
    throw e;
  }
  finishPendingReview(isSameProblem ? container.firstElementChild : null);
}

reviewButton.dataset.label = '리뷰 받기';
reviewButton.dataset.loadingLabel = '리뷰하는 중...';
reviewButton.addEventListener('click', submitReview);

function buildPendingPushHtml() {
  return `
    <h3>리뷰 없이 먼저 올리기</h3>
    <p class="description">
      코드와 문제 정보만 GitHub에 올립니다. 왼쪽에 적힌 문제와 코드를 그대로 올리니, 고쳤다면 고친 값이 올라갑니다.
      나중에 기록에서 AI 리뷰를 받으면 기록과 README가 함께 바뀝니다.
    </p>
    <div class="action-row">
      <button type="button" id="pending-push-btn" class="btn-primary"
        data-label="리뷰 없이 GitHub에 올리기" data-loading-label="올리는 중...">리뷰 없이 GitHub에 올리기</button>
      <span id="pending-push-msg" class="action-msg" aria-live="polite"></span>
    </div>`;
}

async function pushPendingReview() {
  const button = document.getElementById('pending-push-btn');
  const messageElement = document.getElementById('pending-push-msg');
  setLoading(button, true);
  messageElement.textContent = '';
  messageElement.className = 'action-msg';
  // 입력값은 클릭 시점에 다시 읽는다 — 리뷰 실패 후 문제 번호나 코드를 고쳤을 수 있다.
  const pendingPayload = readReviewPayload();
  const solveTime = reviewSolveTime;
  if (!pendingPayload.language) {
    setLoading(button, false);
    messageElement.textContent = LANGUAGE_UNKNOWN_MESSAGE;
    messageElement.classList.add('bad');
    return;
  }
  let data;
  try {
    data = await postJson(
      '/api/review/pending',
      pendingPayload,
      '올리지 못했습니다.'
    );
  } catch (e) {
    setLoading(button, false);
    messageElement.textContent = e.message;
    messageElement.classList.add('bad');
    return;
  }
  button.disabled = true;
  button.textContent = '올렸습니다';
  messageElement.textContent = `${data.repository || 'GitHub'}에 올렸습니다. 리뷰는 기록에서 받을 수 있습니다.`;
  messageElement.classList.add('ok');
  finishReviewedProblem(pendingPayload.code, solveTime);
}

function renderPendingPushFallback(container) {
  const box = document.createElement('div');
  box.className = 'review-body';
  box.innerHTML = buildPendingPushHtml();
  container.appendChild(box);

  document
    .getElementById('pending-push-btn')
    .addEventListener('click', pushPendingReview);
}

function buildReviewResultHtml(review) {
  return `
    <div class="review-body">
      ${buildReviewProblemHtml(review)}
      ${buildReviewSummaryHtml(review)}
      ${buildReviewFeedbackHtml(review)}
      <div class="action-row">
        <button type="button" id="push-github-btn" class="btn-secondary"
          data-label="GitHub에 올리기" data-loading-label="올리는 중...">GitHub에 올리기</button>
        <span id="push-github-msg" class="action-msg" aria-live="polite"></span>
      </div>
    </div>`;
}

// 뷰어가 받아 둔 본문 섹션은 같은 플랫폼의 같은 문제일 때만 쓴다.
function findViewerSections(review) {
  return currentProblem?.platform === review.platform &&
    currentProblem?.reference === review.problem_reference
    ? currentProblem.sections
    : null;
}

/** 붙여 넣은 본문. 리뷰를 기다리는 사이 문제를 바꿨으면 입력칸은 다른 문제의 것이라, 요청에 실은 본문을 쓴다. */
function findPastedStatement(reviewed) {
  const current = readReviewPayload();
  const isSameProblem = ['platform', 'problem_id', 'problem_reference'].every(
    field => current[field] === reviewed[field]
  );
  return (isSameProblem ? current : reviewed).problem_statement;
}

function buildPushReviewBody(review, reviewed, code, language) {
  const viewerSections = findViewerSections(review);
  return {
    platform: review.platform,
    problem_reference: review.problem_reference,
    title: review.title,
    tier_name: review.tier_name,
    tags: review.tags,
    code,
    language,
    url: review.problem_url,
    // 붙여넣은 본문이 먼저다 — 서버 resolve_statement 와 같은 우선순위여야 한다.
    description:
      findPastedStatement(reviewed) || viewerSections?.statement || '',
    input_description: viewerSections?.input || '',
    output_description: viewerSections?.output || '',
  };
}

async function pushReviewToGithub(review, reviewed) {
  const button = document.getElementById('push-github-btn');
  const messageElement = document.getElementById('push-github-msg');
  const {code, language} = readCodeAndLanguage();
  // README 의 리뷰는 리뷰받은 코드에 대한 것이다 — 지금 코드를 올리면 저장소 안에서
  // 코드와 리뷰가 어긋나고, 언어가 바뀌었으면 옛 확장자 파일이 그대로 남는다.
  const changed = code !== reviewed.code || language !== reviewed.language;
  if (changed && !confirm(CODE_CHANGED_CONFIRM)) return;
  setLoading(button, true);
  messageElement.textContent = '';
  messageElement.className = 'action-msg';
  let data;
  try {
    data = await postJson(
      '/api/push-review',
      buildPushReviewBody(review, reviewed, code, language),
      '올리지 못했습니다.'
    );
  } catch (e) {
    setLoading(button, false);
    messageElement.textContent = e.message;
    messageElement.classList.add('bad');
    return;
  }
  button.disabled = true;
  button.textContent = '올렸습니다';
  messageElement.textContent = `${data.repository || 'GitHub'}에 올렸습니다.`;
  messageElement.classList.add('ok');
}

// reviewed 는 리뷰 요청 본문이다 — 응답을 기다리는 사이 입력칸이 바뀔 수 있어, 올릴 때 지금 값과 비교한다.
function renderReview(container, review, reviewed) {
  container.innerHTML = buildReviewResultHtml(review);
  document
    .getElementById('push-github-btn')
    .addEventListener('click', () => pushReviewToGithub(review, reviewed));
  askDifficulty(container, review);
  showSimilarWeaknesses(container, review);
}

// ── 코드와 리뷰를 나누는 손잡이 ──
attachPaneSplitter({
  handle: document.getElementById('review-split-handle'),
  container: reviewSplit,
  orientation: 'vertical',
  cssVariable: '--split-left',
  storageKey: 'review:split:v1:left',
  defaultPercent: 50,
  minPixels: readCssPixels(reviewSplit, '--pm-left-min'),
  minRemainingPixels:
    readCssPixels(reviewSplit, '--pm-right-min') +
    readCssPixels(reviewSplit, '--pm-split-w'),
  handleResize: () =>
    setTimeout(() => window.codeMirrorEditors?.['code-input']?.refresh(), 0),
});
