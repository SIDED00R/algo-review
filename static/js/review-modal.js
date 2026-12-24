// 기록 창 — 문제 하나의 모든 회차, 메모와 즐겨찾기, 언어별 풀이, 제출 코드 비교, AI 리뷰 다시 받기.

// 요청 세대 — 목록의 행을 연달아 누르면 먼저 누른 문제의 늦은 응답이
// 나중에 연 창의 내용을 덮는다.
let reviewModalToken = 0;

// 재리뷰가 진행 중인 문제의 `platform:reference` 집합. 진행 중 상태를 버튼에만 두면 회차를 바꾸거나 창을 다시 열 때
// 사라져, 같은 문제의 AI 리뷰를 두 번 요청한다.
const rereviewingKeys = new Set();

/** 회차 목록. reviews 는 최신 회차가 앞이다. */
function buildLedgerHtml(reviews, activeIndex) {
  return reviews
    .map(
      (review, i) => `
      <button type="button" class="ledger-row is-clickable ${i === activeIndex ? 'active' : ''}" ${i === activeIndex ? 'aria-current="true"' : ''} data-index="${i}">
        <span class="ledger-sequence">${reviews.length - i}차</span>
        <span>${escapeHtml(formatLocalDate(review.created_at))}</span>
        <span class="ledger-meta">${escapeHtml([review.complexity, review.language].filter(Boolean).join(', '))}</span>
        ${buildEfficiencyHtml(review.efficiency)}
      </button>`
    )
    .join('');
}

function buildReviewModalHtml(reviews, mark, activeIndex) {
  const first = reviews[0];
  const tagsHtml = (first.tags || [])
    .map(tag => `<span class="tag">${escapeHtml(tag)}</span>`)
    .join('');
  return `
      <div class="modal-head">
        ${buildHexagonHtml(first.platform, first)}
        <div class="item-main">
          <h2><a href="${escapeHtml(getProblemUrl(first))}" target="_blank" rel="noopener noreferrer">${escapeHtml(first.title)}</a></h2>
          <p class="description">${escapeHtml(getProblemName(first))}, ${reviews.length}번 제출</p>
        </div>
        ${buildFavoriteButtonHtml()}
      </div>
      ${tagsHtml ? `<div class="tag-list">${tagsHtml}</div>` : ''}
      <div class="modal-section"><h3>제출</h3><div class="ledger">${buildLedgerHtml(reviews, activeIndex)}</div></div>
      <div id="submission-detail-area" class="modal-section" tabindex="-1"></div>
      <div class="modal-section"><h3>메모</h3>${buildNoteHtml(mark.note)}</div>
      <div id="language-solutions-area" class="modal-section"></div>`;
}

function bindLedgerRows(content, reviews) {
  const rows = [...content.querySelectorAll('.ledger-row[data-index]')];
  rows.forEach(ledgerButton => {
    ledgerButton.addEventListener('click', () => {
      rows.forEach(rowButton => {
        rowButton.classList.remove('active');
        rowButton.removeAttribute('aria-current');
      });
      ledgerButton.classList.add('active');
      ledgerButton.setAttribute('aria-current', 'true');
      renderReviewDetail(reviews, Number(ledgerButton.dataset.index));
      // 포커스는 누른 회차 버튼에 머문다 — 바뀐 상세로 옮겨야 결과 위치가 전달된다.
      document.getElementById('submission-detail-area').focus();
    });
  });
}

/** 기록 창을 연다. index 는 먼저 보일 회차다(0 이 최신). 회차 id 만 알면 reviewId 로 넘긴다. */
async function openReviewModal(
  platform,
  problemReference,
  index = 0,
  reviewId = null
) {
  const modal = document.getElementById('review-modal');
  const content = document.getElementById('modal-content');
  const token = ++reviewModalToken;
  const noteSaved = flushProblemNote();
  modal.classList.remove('hidden');
  content.innerHTML =
    '<div class="empty-note"><span class="spinner"></span> 불러오는 중...</div>';
  recoverModalFocus(modal);

  let data;
  try {
    await noteSaved;
    data = await fetchJsonOk(
      buildProblemUrl('/api/reviews/problem', platform, problemReference),
      undefined,
      '기록을 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== reviewModalToken) return;
    showError(content, e.message);
    return;
  }
  if (token !== reviewModalToken) return;
  if (!data.reviews.length) {
    showError(content, '기록이 없습니다.');
    return;
  }
  renderReviewModal(content, data, index, reviewId);
}

/** 조회한 기록으로 창을 채운다. reviews 는 한 회차 이상이고, index 와 reviewId 는 openReviewModal 의 것이다. */
function renderReviewModal(content, {reviews, mark}, index, reviewId) {
  const token = reviewModalToken;
  const {platform, problem_reference: problemReference} = reviews[0];
  const foundIndex = reviews.findIndex(review => review.id === reviewId);
  const shownIndex =
    foundIndex >= 0 ? foundIndex : Math.min(index, reviews.length - 1);
  content.innerHTML = buildReviewModalHtml(reviews, mark, shownIndex);
  bindProblemMark(content, platform, problemReference, mark);
  bindLedgerRows(content, reviews);
  renderReviewDetail(reviews, shownIndex);
  // 언어별 풀이는 따로 조회한다 — 늦거나 실패해도 리뷰 기록은 먼저 보인다.
  renderLanguageSolutionsBox(
    document.getElementById('language-solutions-area'),
    reviews[0],
    () => token === reviewModalToken
  );
}

function buildReviewDetailHtml(review, isPending, actionHtml, hasPrevious) {
  return `
    <div class="review-body">
      ${buildReviewSummaryHtml(review)}
      ${isPending ? '' : buildReviewFeedbackHtml(review)}
      ${actionHtml}
      <div>
        <div class="field-head">
          <h3>제출 코드</h3>
          <button type="button" id="reuse-code-btn" class="btn-ghost">이 코드로 다시 풀기</button>
          ${hasPrevious ? '<button type="button" id="code-diff-btn" class="btn-ghost" aria-pressed="false">이전 회차와 비교</button>' : ''}
        </div>
        <div id="submitted-code">${buildSubmittedCodeHtml(review)}</div>
      </div>
    </div>`;
}

function buildSubmittedCodeHtml(review) {
  return `<pre class="code-block">${escapeHtml(review.code)}</pre>`;
}

/** 제출 코드 자리를 이전 회차에서 바뀐 줄 표시로 바꾸거나 되돌린다. */
function toggleCodeDiff(button, review, previous) {
  const isComparing = button.getAttribute('aria-pressed') !== 'true';
  button.setAttribute('aria-pressed', String(isComparing));
  button.textContent = isComparing ? '제출 코드만 보기' : '이전 회차와 비교';
  document.getElementById('submitted-code').innerHTML = isComparing
    ? buildCodeDiffHtml(previous.code, review.code)
    : buildSubmittedCodeHtml(review);
}

function renderReviewDetail(reviews, index) {
  const review = reviews[index];
  const isPending = review.efficiency === PENDING_EFFICIENCY;
  const actionHtml = buildRereviewActionHtml(review, isPending, index === 0);
  const previous = reviews[index + 1];
  const detailArea = document.getElementById('submission-detail-area');
  detailArea.innerHTML = buildReviewDetailHtml(
    review,
    isPending,
    actionHtml,
    Boolean(previous)
  );
  if (!isPending) {
    askDifficulty(detailArea, review);
    showSimilarWeaknesses(detailArea, review);
  }

  document
    .getElementById('code-diff-btn')
    ?.addEventListener('click', event =>
      toggleCodeDiff(event.currentTarget, review, previous)
    );
  bindRereviewButton(review);
  // 고른 회차의 코드를 그대로 쓰므로 과거 회차에도 준다.
  document.getElementById('reuse-code-btn').addEventListener('click', () => {
    if (!confirmEditorOverwrite()) return;
    closeReviewModal();
    fillReviewForm(review, reviews.length - index, reviews.length);
  });
}

// 재리뷰 / 문서 재업로드 액션 영역. 서버는 누른 회차가 아니라 문제의 최신 회차를 처리하므로
// 최신 회차에서만 버튼을 준다.
function buildRereviewActionHtml(review, isPending, isLatest) {
  if (!isLatest) {
    return isPending
      ? '<div class="alert">리뷰를 받지 않은 회차입니다. AI 리뷰는 최신 회차만 받을 수 있어 이대로 남습니다.</div>'
      : '';
  }

  const label = isPending ? 'AI 리뷰 받기' : 'GitHub 문서 다시 올리기';
  const notice = isPending
    ? '<div class="alert">아직 리뷰를 받지 않았습니다. 아래 버튼을 누르면 기록과 GitHub README가 함께 바뀝니다.</div>'
    : '';
  return `${notice}
    <div class="action-row">
      <button type="button" id="rereview-btn" class="${isPending ? 'btn-primary' : 'btn-secondary'} btn-sm"
        data-platform="${escapeHtml(review.platform)}" data-problem-reference="${escapeHtml(review.problem_reference)}"
        data-label="${escapeHtml(label)}" data-loading-label="처리 중... (리뷰는 10~20초)">${label}</button>
      <span id="rereview-msg" class="action-msg" aria-live="polite"></span>
    </div>`;
}

/** 지금 보이는 회차의 재리뷰 버튼. 그 회차에 버튼이 없거나 다른 문제의 창이면 null. */
function findRereviewButton(platform, problemReference) {
  const button = document.getElementById('rereview-btn');
  const isSameProblem =
    button?.dataset.platform === platform &&
    button.dataset.problemReference === problemReference;
  return isSameProblem ? button : null;
}

function bindRereviewButton({platform, problem_reference: problemReference}) {
  const button = findRereviewButton(platform, problemReference);
  if (!button) return;
  button.addEventListener('click', () =>
    runRereview(platform, problemReference)
  );
  if (rereviewingKeys.has(`${platform}:${problemReference}`)) {
    setLoading(button, true);
  }
}

function showRereviewError(platform, problemReference, message) {
  const button = findRereviewButton(platform, problemReference);
  if (!button) return;
  setLoading(button, false);
  const messageElement = document.getElementById('rereview-msg');
  messageElement.textContent = message;
  messageElement.classList.add('bad');
}

/**
 * 재리뷰한 문제가 아직 기록 창에 보이는지. 기다리는 사이 창을 닫거나 다른 문제를 열 수 있다.
 * 시작한 창이 그대로이거나(modalToken), 다시 연 창에 이 문제의 버튼이 있으면 보이는 것이다.
 */
function isRereviewShown(platform, problemReference, modalToken) {
  if (document.getElementById('review-modal').classList.contains('hidden')) {
    return false;
  }
  return (
    modalToken === reviewModalToken ||
    findRereviewButton(platform, problemReference) !== null
  );
}

async function runRereview(platform, problemReference) {
  const key = `${platform}:${problemReference}`;
  const modalToken = reviewModalToken; // 이 재리뷰를 시작한 창의 세대
  rereviewingKeys.add(key);
  setLoading(findRereviewButton(platform, problemReference), true);
  const messageElement = document.getElementById('rereview-msg');
  messageElement.textContent = '';
  messageElement.className = 'action-msg';

  let data;
  try {
    data = await fetchJsonOk(
      buildProblemUrl('/api/rereview', platform, problemReference),
      {method: 'POST'},
      '리뷰를 받지 못했습니다.'
    );
  } catch (e) {
    showRereviewError(platform, problemReference, e.message);
    return;
  } finally {
    rereviewingKeys.delete(key);
  }
  if (!data.pushed) {
    alert(
      `${data.detail || 'GitHub 갱신에 실패했습니다.'}\n\n` +
        "최신 회차의 'GitHub 문서 다시 올리기'를 누르면 업로드만 다시 합니다. 리뷰는 다시 받지 않습니다."
    );
  }
  if (isRereviewShown(platform, problemReference, modalToken)) {
    await openReviewModal(platform, problemReference);
  }
  loadHistory();
  refreshHome();
  refreshWaitingRound(platform, problemReference);
}

// 닫기 경로를 한 곳으로 모은다 — 세대 토큰 무효화와 .hidden 부여가 항상 함께 일어나야
// 진행 중인 조회의 늦은 응답이 닫힌 창에 렌더되지 않는다.
function closeReviewModal() {
  const noteSaved = flushProblemNote();
  reviewModalToken++;
  document.getElementById('review-modal').classList.add('hidden');
  // 문제 풀이 창 위에서 열었으면 그 창의 메모가 옛 내용이다.
  noteSaved.then(refreshProblemPanels);
}

document
  .getElementById('modal-close')
  .addEventListener('click', closeReviewModal);
registerModal('review-modal', closeReviewModal, {
  initialFocus: '#modal-close',
});
document.getElementById('review-modal').addEventListener('click', event => {
  if (event.target === event.currentTarget) closeReviewModal();
});
