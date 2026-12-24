// 추천받은 문제에 남기는 반응 — 추천 카드의 '관심 없음'과, AI 리뷰를 받은 뒤에 묻는 난이도 평가. 다음 추천에 쓴다.

// 추천으로 보였고 아직 반응을 남기지 않은 문제 [`platform:reference`, …]. 최근에 보인 문제가 뒤에 있다.
// 난이도 평가는 다음 추천의 난이도를 옮기므로 이 목록에 있는 문제에만 묻는다.
const RECOMMENDED_PROBLEMS_KEY = 'recommend:unrated:v1';
const RECOMMENDED_PROBLEMS_LIMIT = 1000;

const readRecommendedProblems = () =>
  readLocalStorage(RECOMMENDED_PROBLEMS_KEY) || [];

function forgetRecommendedProblem(platform, reference) {
  const key = `${platform}:${reference}`;
  writeLocalStorage(
    RECOMMENDED_PROBLEMS_KEY,
    readRecommendedProblems().filter(savedKey => savedKey !== key)
  );
}

/** 추천으로 화면에 보인 문제를 기억한다. */
function rememberRecommendedProblem(platform, reference) {
  forgetRecommendedProblem(platform, reference);
  writeLocalStorage(
    RECOMMENDED_PROBLEMS_KEY,
    [...readRecommendedProblems(), `${platform}:${reference}`].slice(
      -RECOMMENDED_PROBLEMS_LIMIT
    )
  );
}

/** 반응 하나를 저장한다. 빈 값은 남긴 반응을 지운다. */
async function saveRecommendFeedback(platform, reference, feedback) {
  if (feedback) {
    await postJson(
      '/api/recommend/feedback',
      {platform, problem_reference: reference, feedback},
      '반응을 저장하지 못했습니다.'
    );
    forgetRecommendedProblem(platform, reference);
  } else {
    await fetchJsonOk(
      buildProblemUrl('/api/recommend/feedback', platform, reference),
      {method: 'DELETE'},
      '반응을 되돌리지 못했습니다.'
    );
    rememberRecommendedProblem(platform, reference);
  }
}

function buildFeedbackButtonHtml({key, label}, className) {
  return `<button type="button" class="${className}" data-feedback="${escapeHtml(key)}">${escapeHtml(label)}</button>`;
}

/** 반응 버튼(choicesHtml)을 넣는다. 고르면 고른 반응과 되돌리기만 남는다. */
function showFeedbackChoices(box, platform, reference, choicesHtml) {
  box.innerHTML = choicesHtml;
  box.addEventListener('click', async event => {
    const button = event.target.closest('[data-feedback]');
    if (!button) return;
    const buttons = box.querySelectorAll('button');
    const {feedback} = button.dataset;
    buttons.forEach(choice => (choice.disabled = true));
    try {
      await saveRecommendFeedback(platform, reference, feedback);
    } catch (e) {
      buttons.forEach(choice => (choice.disabled = false));
      alert(e.message);
      return;
    }
    box.innerHTML = feedback
      ? `<span class="hint">${escapeHtml(button.textContent)}, 다음 추천에 반영합니다</span>
         ${buildFeedbackButtonHtml({key: '', label: '되돌리기'}, 'btn-ghost')}`
      : choicesHtml;
    box.querySelector('button').focus();
  });
}

/** 추천 카드의 '관심 없음'. */
function showDislikeButton(box, platform, reference) {
  showFeedbackChoices(
    box,
    platform,
    reference,
    buildFeedbackButtonHtml(
      APPLICATION_METADATA.recommend_dislike,
      'btn-ghost is-quiet'
    )
  );
}

/** 추천받은 문제의 리뷰면 판정 아래에서 난이도를 묻는다. container 는 buildReviewSummaryHtml 을 담은 요소다. */
function askDifficulty(container, {platform, problem_reference: reference}) {
  if (!readRecommendedProblems().includes(`${platform}:${reference}`)) return;
  const box = document.createElement('div');
  box.className = 'action-row';
  box.setAttribute('role', 'group');
  box.setAttribute('aria-label', '난이도 평가');
  container.querySelector('.summary-grid').after(box);
  const buttonsHtml = APPLICATION_METADATA.difficulty_ratings
    .map(rating => buildFeedbackButtonHtml(rating, 'btn-secondary btn-sm'))
    .join('');
  showFeedbackChoices(
    box,
    platform,
    reference,
    `<span>추천받은 문제입니다. 난이도는 어땠나요?</span>${buttonsHtml}`
  );
}
