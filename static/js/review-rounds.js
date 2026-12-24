// 코드 리뷰 화면의 오른쪽 — 고른 문제의 지난 리뷰를 회차 탭으로 보이고, 새로 받은 리뷰를 맨 앞에 더한다.
const reviewRoundTabs = document.getElementById('review-rounds');
const reviewResult = document.getElementById('review-result');

// 고른 문제의 회차들(최신이 앞)과 조회 세대 — 문제를 바꾼 뒤 늦게 온 응답을 버린다.
let reviewRounds = [];
let reviewRoundsToken = 0;
// 이 화면에서 방금 받은 리뷰의 요소. 최신 회차 탭은 이것을 그대로 다시 보인다 — 새로 그리면 GitHub 에 올린 버튼이 처음으로 돌아간다.
let freshReview = null;
// 리뷰를 기다리는 동안에는 늦게 온 지난 회차가 기다리는 표시를 덮지 않는다.
let isReviewPending = false;

function showReviewPlaceholder() {
  reviewResult.innerHTML = `
    <p class="empty-note">코드를 쓰고 리뷰 받기를 누르면 여기에 결과가 나옵니다.</p>`;
}

/** 문제를 바꾸면 앞 문제의 회차와 결과를 치운다. */
function clearReviewRounds() {
  reviewRoundsToken++;
  reviewRounds = [];
  freshReview = null;
  renderReviewRoundTabs(0);
  if (!isReviewPending) showReviewPlaceholder();
}

function startPendingReview() {
  isReviewPending = true;
  freshReview = null;
  reviewResult.innerHTML =
    '<div class="alert"><span class="spinner"></span> 코드를 읽는 중입니다. 10~20초 걸립니다.</div>';
}

/** 리뷰 요청이 끝났다. 고른 문제의 리뷰를 받았으면 화면에 그린 그 요소를 준다. */
function finishPendingReview(received = null) {
  isReviewPending = false;
  freshReview = received;
  // 오류나 다른 문제의 리뷰가 보이는 중이다. 켜진 탭이 있으면 그 회차의 내용으로 읽힌다.
  if (!received) markActiveButton([...reviewRoundTabs.children], null);
}

/** 리뷰를 기다리던 최신 회차가 기록 창에서 리뷰를 받았으면 회차를 다시 읽는다. */
function refreshWaitingRound(platform, reference) {
  const latest = reviewRounds[0];
  if (
    latest?.efficiency === PENDING_EFFICIENCY &&
    latest.platform === platform &&
    latest.problem_reference === reference
  ) {
    loadReviewRounds(platform, reference);
  }
}

async function loadReviewRounds(platform, reference) {
  const token = ++reviewRoundsToken;
  let data;
  try {
    data = await fetchJsonOk(
      buildProblemUrl('/api/reviews/problem', platform, reference),
      undefined,
      '지난 리뷰를 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token === reviewRoundsToken && !isReviewPending && !freshReview) {
      showError(reviewResult, e.message);
    }
    return;
  }
  if (token !== reviewRoundsToken) return;
  reviewRounds = data.reviews;
  renderReviewRoundTabs(0);
  if (reviewRounds.length && !isReviewPending && !freshReview) {
    showReviewRound(0);
  }
}

function renderReviewRoundTabs(activeIndex) {
  reviewRoundTabs.classList.toggle('hidden', !reviewRounds.length);
  reviewRoundTabs.replaceChildren(
    ...reviewRounds.map((_, i) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'tab';
      button.textContent = `${reviewRounds.length - i}차${i ? '' : ' 리뷰'}`;
      button.addEventListener('click', () => {
        markActiveButton([...reviewRoundTabs.children], button);
        showReviewRound(i);
      });
      return button;
    })
  );
  if (reviewRounds.length) {
    markActiveButton(
      [...reviewRoundTabs.children],
      reviewRoundTabs.children[activeIndex]
    );
  }
}

function showReviewRound(index) {
  if (index === 0 && freshReview) {
    reviewResult.replaceChildren(freshReview);
    return;
  }
  const review = reviewRounds[index];
  const isWaiting = review.efficiency === PENDING_EFFICIENCY;
  const waitingText =
    index === 0
      ? '아직 리뷰를 받지 않은 제출입니다. 기록 창에서 AI 리뷰를 받을 수 있습니다.'
      : '리뷰를 받지 않은 회차입니다. AI 리뷰는 최신 회차만 받을 수 있어 이대로 남습니다.';
  const contentHtml = isWaiting
    ? `<div class="alert">${waitingText}</div>`
    : `${buildReviewSummaryHtml(review)}${buildReviewFeedbackHtml(review)}`;
  reviewResult.innerHTML = `
    <div class="review-body">
      ${buildReviewProblemHtml(review)}
      ${contentHtml}
      <div class="action-row">
        <button type="button" class="btn-secondary" data-round-load>이 코드 불러오기</button>
        <button type="button" class="btn-secondary" data-round-open>기록 창에서 보기</button>
        <span class="hint">${escapeHtml(formatLocalDateTime(review.created_at))}에 제출</span>
      </div>
    </div>`;
  reviewResult
    .querySelector('[data-round-load]')
    .addEventListener('click', () => {
      if (!confirmEditorOverwrite()) return;
      fillReviewForm(review, reviewRounds.length - index, reviewRounds.length);
    });
  reviewResult
    .querySelector('[data-round-open]')
    .addEventListener('click', () =>
      openReviewModal(review.platform, review.problem_reference, index)
    );
  if (!isWaiting) {
    askDifficulty(reviewResult, review);
    showSimilarWeaknesses(reviewResult, review);
  }
}

showReviewPlaceholder();
