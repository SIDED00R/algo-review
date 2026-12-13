const platformSelect = document.getElementById('problem-platform');
const problemIdInput = document.getElementById('problem-id');
const problemIdHelp = document.getElementById('problem-id-help');

function syncProblemInputUi() {
  const specification = getPlatformSpecification(platformSelect.value);
  problemIdInput.placeholder = specification.placeholder;
  problemIdHelp.textContent = specification.help;
}

platformSelect.addEventListener('change', syncProblemInputUi);
syncProblemInputUi();

const reviewButton = document.getElementById('review-btn');
reviewButton.dataset.label = '분석 시작';
reviewButton.dataset.loadingLabel = '분석 중...';

const CODE_CHANGED_CONFIRM =
  '분석 이후 코드나 언어가 바뀌었습니다.\n' +
  'README 에는 분석 당시 코드에 대한 리뷰가 들어갑니다 — 지금 코드로 그대로 올릴까요?\n\n' +
  "취소하고 '분석 시작' 을 다시 누르면 둘이 맞습니다.";
// '자동 감지' 는 실패할 수 있다 — 어느 패턴에도 맞지 않는 코드와 PyPy3 는 '' 가 된다.
// 서버가 빈 언어를 400 으로 막으므로 왕복 전에 정확한 이유로 안내한다.
const LANGUAGE_UNKNOWN_MESSAGE =
  '코드에서 언어를 알아내지 못했습니다. 언어를 직접 선택해주세요.';

// 코드 에디터 + 언어 선택 값 — 리뷰 요청과 GitHub push 가 함께 쓴다.
function readCodeAndLanguage() {
  const code = window.getEditorValue('code-input').trim();
  const languageSelect = document.getElementById('code-language');
  return {
    code,
    language: (languageSelect && languageSelect.value) || detectLanguage(code),
  };
}

// 입력 폼 전체를 현재 값으로 읽어 요청 본문을 만든다 — 리뷰 요청과 대기 push 가 공유한다.
function readReviewPayload() {
  const platform = platformSelect.value || 'boj';
  const specification = getPlatformSpecification(platform);
  const problemId = document.getElementById('problem-id').value.trim();
  const problemStatement = document
    .getElementById('problem-statement')
    .value.trim();
  const payload = {
    platform,
    ...readCodeAndLanguage(),
    problem_statement: problemStatement || null,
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
  const problemId = document.getElementById('problem-id').value.trim();
  const result = document.getElementById('review-result');
  const payload = readReviewPayload();
  const inputError = findReviewInputError(problemId, payload);
  if (inputError) {
    showError(result, inputError);
    return;
  }

  setLoading(reviewButton, true);
  result.classList.remove('hidden');
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 코드를 분석 중입니다... (10~20초 소요)</div>';

  try {
    const data = await fetchJsonOk(
      '/api/review',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload),
      },
      '분석 실패'
    );
    renderReview(result, data, payload);
  } catch (e) {
    // LLM 토큰이 없어 리뷰가 안 되는 경우가 있다 — 등록 자체가 막히지 않게 대기 push 경로를 준다.
    showError(result, e.message);
    renderPendingPushFallback(result);
  } finally {
    setLoading(reviewButton, false);
  }
}

reviewButton.addEventListener('click', submitReview);

function buildPendingPushHtml() {
  return `
    <h4>리뷰 없이 먼저 올리기</h4>
    <p class="desc">
      AI 리뷰 없이 코드와 문제 정보만 GitHub에 올립니다. 위 입력값을 그대로 사용하므로
      문제 번호나 코드를 고쳤다면 고친 값으로 올라갑니다.
      나중에 '리뷰 기록' 탭에서 AI 리뷰를 실행하면 리뷰 기록과 README가 함께 갱신됩니다.
    </p>
    <div class="action-row">
      <button id="pending-push-btn" class="btn-primary btn-sm"
        data-label="리뷰 없이 GitHub에 올리기" data-loading-label="올리는 중...">
        리뷰 없이 GitHub에 올리기
      </button>
      <span id="pending-push-msg" class="action-msg"></span>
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
  if (!pendingPayload.language) {
    setLoading(button, false);
    messageElement.textContent = LANGUAGE_UNKNOWN_MESSAGE;
    messageElement.classList.add('bad');
    return;
  }
  try {
    const data = await fetchJsonOk(
      '/api/review/pending',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(pendingPayload),
      },
      'push 실패'
    );
    button.disabled = true;
    button.textContent = '완료';
    messageElement.textContent = `${data.repository || ''}에 push 완료 (리뷰 대기)`;
    messageElement.classList.add('ok');
  } catch (e) {
    setLoading(button, false);
    messageElement.textContent = e.message;
    messageElement.classList.add('bad');
  }
}

function renderPendingPushFallback(container) {
  const box = document.createElement('div');
  box.className = 'result-card';
  box.innerHTML = buildPendingPushHtml();
  container.appendChild(box);

  document
    .getElementById('pending-push-btn')
    .addEventListener('click', pushPendingReview);
}

function buildReviewProblemHtml(review) {
  const badgeClass = getDifficultyClass(review.platform, review.tier);
  const tagsHtml = review.tags
    .map(tag => `<span class="tag">${escapeHtml(tag)}</span>`)
    .join('');
  // 배지는 약칭(G5·Easy), 전체 이름은 title 로 둔다. 약칭이 없는 난이도(CF 리뷰·Unrated)는 이름 그대로다.
  const level = findLevel(review.platform, review.tier);
  const tierName = escapeHtml(review.tier_name);
  return `
        <div class="problem-header">
          <span class="tier-badge ${badgeClass} ${level ? getBadgeSizeClass(review.platform) : ''}"
                title="${tierName}">${level ? escapeHtml(level.short) : tierName}</span>
          <span class="problem-title">
            <a href="${escapeHtml(getProblemUrl(review))}" target="_blank" rel="noopener noreferrer">${escapeHtml(review.title)}</a>
            <span class="problem-title-id">#${escapeHtml(getProblemLabel(review))}</span>
          </span>
        </div>
        <div class="tag-list">${tagsHtml || '<span class="tag">태그 없음</span>'}</div>`;
}

function buildReviewSummaryHtml(review) {
  const betterAlgorithmHtml = review.better_algorithm
    ? `<div class="summary-item"><div class="summary-label">더 나은 알고리즘</div><div class="summary-value summary-value-sm">${escapeHtml(review.better_algorithm)}</div></div>`
    : '';
  return `
        <div class="summary-grid">
          <div class="summary-item">
            <div class="summary-label">시간복잡도</div>
            <div class="summary-value summary-value-mono">${escapeHtml(review.complexity || 'N/A')}</div>
          </div>
          <div class="summary-item">
            <div class="summary-label">공간복잡도</div>
            <div class="summary-value summary-value-mono">${escapeHtml(review.space_complexity || 'N/A')}</div>
          </div>
          ${betterAlgorithmHtml}
        </div>`;
}

function buildReviewFeedbackHtml(review) {
  const strengthsHtml =
    (review.strengths || [])
      .map(strength => `<li>${escapeHtml(strength)}</li>`)
      .join('') || '<li>-</li>';
  const weaknessesHtml =
    (review.weaknesses || [])
      .map(weakness => `<li>${escapeHtml(weakness)}</li>`)
      .join('') || '<li>-</li>';
  return `
        <div class="points-grid">
          <div class="points-box good"><h4>잘한 점</h4><ul>${strengthsHtml}</ul></div>
          <div class="points-box bad"><h4>개선할 점</h4><ul>${weaknessesHtml}</ul></div>
        </div>
        <div class="feedback-box">
          <h4>상세 피드백</h4>
          <div class="markdown-body">${renderMarkdown(review.feedback)}</div>
        </div>`;
}

function buildReviewResultHtml(review) {
  return `
    <div class="result-card box">
      <div class="box-header">
        <h3 class="box-title">AI 리뷰 결과</h3>
        <span class="eff-label ${getEfficiencyClass(review.efficiency)} push-right">${escapeHtml(getEfficiencyLabel(review.efficiency))}</span>
      </div>
      <div class="box-body">${buildReviewProblemHtml(review)}${buildReviewSummaryHtml(review)}${buildReviewFeedbackHtml(review)}
        <div class="action-row">
          <button id="push-github-btn" class="btn-primary btn-sm"
            data-label="GitHub에 올리기" data-loading-label="올리는 중...">
            GitHub에 올리기
          </button>
          <button type="button" id="review-again-btn" class="btn-secondary btn-sm">다시 리뷰</button>
          <span id="push-github-msg" class="action-msg"></span>
        </div>
      </div>
    </div>
  `;
}

// 뷰어가 받아 둔 본문 섹션은 같은 플랫폼의 같은 문제일 때만 쓴다.
function findViewerSections(review) {
  return _currentProblem?.platform === review.platform &&
    _currentProblem?.reference === review.problem_reference
    ? _currentProblem.sections
    : null;
}

function buildPushReviewBody(review, code, language) {
  const viewerSections = findViewerSections(review);
  const pastedStatement =
    document.getElementById('problem-statement')?.value?.trim() || '';
  return JSON.stringify({
    platform: review.platform,
    problem_reference: review.problem_reference,
    title: review.title,
    tier_name: review.tier_name,
    tags: review.tags,
    code,
    language,
    url: review.problem_url,
    // 붙여넣은 본문이 먼저다 — 서버 resolve_statement 와 같은 우선순위여야 한다.
    description: pastedStatement || viewerSections?.statement || '',
    input_description: viewerSections?.input || '',
    output_description: viewerSections?.output || '',
  });
}

async function pushReviewToGithub(review, reviewed) {
  const button = document.getElementById('push-github-btn');
  const messageElement = document.getElementById('push-github-msg');
  const {code, language} = readCodeAndLanguage();
  // README 의 리뷰는 분석 당시 코드에 대한 것이다 — 지금 코드를 올리면 저장소 안에서
  // 코드와 리뷰가 어긋나고, 언어가 바뀌었으면 옛 확장자 파일이 그대로 남는다.
  const changed = code !== reviewed.code || language !== reviewed.language;
  if (changed && !confirm(CODE_CHANGED_CONFIRM)) return;
  setLoading(button, true);
  messageElement.textContent = '';
  messageElement.className = 'action-msg';
  try {
    const data = await fetchJsonOk(
      '/api/push-review',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: buildPushReviewBody(review, code, language),
      },
      'push 실패'
    );
    button.disabled = true;
    button.textContent = '완료';
    messageElement.textContent = `${data.repository || ''}에 push 완료`;
    messageElement.classList.add('ok');
  } catch (e) {
    setLoading(button, false);
    messageElement.textContent = e.message;
    messageElement.classList.add('bad');
  }
}

// reviewed 는 요청에 실은 코드·언어다 — 응답을 기다리는 사이 입력칸이 바뀔 수 있어, 올릴 때 지금 값과 비교한다.
function renderReview(container, review, reviewed) {
  container.innerHTML = buildReviewResultHtml(review);

  // 지금 입력칸의 문제·코드로 리뷰를 다시 받는다 — 위 '분석 시작'과 같은 경로다.
  document.getElementById('review-again-btn').addEventListener('click', () => {
    // 누른 버튼은 아래 click 이 결과 영역을 비우며 사라진다 — 남는 결과 영역으로 포커스를 옮긴다.
    container.tabIndex = -1;
    container.focus();
    reviewButton.click();
  });

  document
    .getElementById('push-github-btn')
    .addEventListener('click', () => pushReviewToGithub(review, reviewed));
}
