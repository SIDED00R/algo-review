// 지난 제출을 편집 가능한 상태로 리뷰 폼에 채운다.
// 진입점 넷이 fillReviewForm 을 쓴다 — 코드 리뷰 화면의 버튼과 지난 회차, 기록 창, 문제 풀이 창.

const loadSubmissionButton = document.getElementById('load-submission-btn');
const loadSubmissionMessage = document.getElementById('load-submission-msg');

// DB 의 language 는 자유 문자열이다("GNU G++17 7.3.0", "PyPy 3-64" 등).
// select 에 없는 값을 대입하면 조용히 실패해 selectedIndex 가 -1 이 된다.
function chooseSubmissionLanguage(language, code) {
  const select = document.getElementById('code-language');
  if (
    language &&
    [...select.options].some(option => option.value === language)
  ) {
    return language;
  }
  // 제출할 때 review.js 도 같은 함수로 폴백한다 — 로더와 제출 경로의 판정이 어긋나지 않는다.
  return detectLanguage(code || '');
}

// 에디터에 편집 중인 코드가 있을 때만 확인한다.
function confirmEditorOverwrite() {
  if (!window.getEditorValue('code-input').trim()) return true;
  return confirm(
    '에디터에 작성 중인 코드가 있습니다. 불러온 코드로 덮어쓸까요?'
  );
}

function buildSubmissionSummary(review, attempt, attemptCount) {
  const submittedDate = formatLocalDate(review.created_at);
  const parts = [`${attempt}차${attempt === attemptCount ? '(최신)' : ''}`];
  if (submittedDate) parts.push(submittedDate);
  parts.push(getEfficiencyLabel(review.efficiency));
  let message =
    `${parts.join(', ')} 코드를 불러왔습니다.` +
    ` 고친 뒤 '리뷰 받기'를 누르면 ${attemptCount + 1}차로 새로 기록됩니다.`;
  // 재리뷰는 최신 회차만 대상이라(routes/rereview.py) 대기 회차 위에 새 제출을 쌓으면
  // 그 회차는 영구히 대기로 남는다.
  if (review.efficiency === PENDING_EFFICIENCY) {
    message +=
      attempt === attemptCount
        ? ' 이 회차는 아직 리뷰를 받지 않았습니다. 새로 제출하면 리뷰 없이 남으니' +
          ' 기록에서 AI 리뷰를 먼저 받으세요.'
        : ' 리뷰를 받지 않은 회차입니다. AI 리뷰는 최신 회차만 받을 수 있어 이대로 남습니다.';
  }
  return message;
}

/** 리뷰 폼을 채우고 코드 리뷰 화면을 연다. review 는 기록의 한 회차이거나 문제 풀이 창이 넘긴
 *  {platform, problem_reference, code, language} 다. attempt·attemptCount 를 주면 몇 회차를 불러왔는지 안내한다. */
function fillReviewForm(review, attempt, attemptCount) {
  const problemPlatformSelect = document.getElementById('problem-platform');
  problemPlatformSelect.value = review.platform || 'boj';
  // change 를 직접 발생시켜야 review.js 가 placeholder·안내문을 갱신한다.
  problemPlatformSelect.dispatchEvent(new Event('change'));

  const problemIdField = document.getElementById('problem-id');
  problemIdField.value = getProblemLabel(review);
  // review.js 가 앞 문제의 이름·예제 결과·풀이 시간을 지우고 새 문제 이름을 읽는다.
  problemIdField.dispatchEvent(new Event('input'));

  // 조건 없이 대입한다. resolve_statement 는 요청에 본문이 있으면 무조건 그것을 쓴다.
  // 이전 문제의 붙여넣은 본문이 남으면 다른 문제가 그 본문으로 리뷰된다.
  const statement = document.getElementById('problem-statement');
  statement.value = review.problem_statement || '';
  document.getElementById('statement-toggle').open = Boolean(statement.value);

  const languageSelect = document.getElementById('code-language');
  languageSelect.value = chooseSubmissionLanguage(review.language, review.code);
  // change 를 발생시켜야 editor.js 가 CodeMirror 모드와 자동완성 사전을 바꾼다.
  languageSelect.dispatchEvent(new Event('change'));

  window.setEditorValue('code-input', review.code || '');
  // 이미 다른 곳에 저장된 코드다 — 고치기 전에는 쓰다 만 코드로 저장하지 않는다.
  settleReviewDraft();

  activateTab('review');
  scrollToTop();
  showLoadedSubmissionMessage(review, attempt, attemptCount, languageSelect);
}

// 명시 behavior 는 base.css 의 `scroll-behavior: auto !important` 를 이긴다
// (CSSOM View) — 감소 모션 설정을 여기서 직접 본다.
function scrollToTop() {
  const prefersReducedMotion = window.matchMedia(
    '(prefers-reduced-motion: reduce)'
  ).matches;
  window.scrollTo({top: 0, behavior: prefersReducedMotion ? 'auto' : 'smooth'});
}

function showLoadedSubmissionMessage(
  review,
  attempt,
  attemptCount,
  languageSelect
) {
  loadSubmissionMessage.classList.remove('hint-bad');
  loadSubmissionMessage.textContent = attempt
    ? buildSubmissionSummary(review, attempt, attemptCount)
    : '';
  if (!languageSelect.value) {
    loadSubmissionMessage.textContent +=
      ' 언어 정보가 없어 자동 감지로 뒀습니다. GitHub에 올리려면 언어를 골라야 합니다.';
  }
}

async function fetchReviews(platform, problemReference) {
  const data = await fetchJsonOk(
    buildProblemUrl('/api/reviews/problem', platform, problemReference),
    undefined,
    '기록 조회 실패'
  );
  return data.reviews || [];
}

/** 번호 칸에는 문제 주소나 LeetCode 번호도 들어가 서버가 푼 식별자로 찾는다. */
async function fetchLatestSubmission(platform, reference) {
  let reviews;
  try {
    const problem = await lookupProblem(platform, reference);
    reviews = await fetchReviews(platform, problem.problem_reference);
  } catch (e) {
    // solved.ac 에 없는 번호로 남긴 기록이 있고, 원래 사이트가 응답하지 않을 때도 있다. 적은 그대로 찾아보고
    // 없으면 처음 오류를 보인다.
    reviews = await fetchReviews(platform, reference).catch(() => []);
    if (!reviews.length) throw e;
  }
  if (!reviews.length) throw new Error('이 문제의 리뷰 기록이 없습니다.');
  return {review: reviews[0], attemptCount: reviews.length};
}

function showLoadSubmissionError(message) {
  loadSubmissionMessage.classList.add('hint-bad');
  loadSubmissionMessage.textContent = message;
}

async function loadLatestSubmission() {
  const platform = platformSelect.value;
  const reference = problemIdInput.value.trim();
  loadSubmissionMessage.classList.remove('hint-bad');
  loadSubmissionMessage.textContent = '';
  if (!reference) {
    showLoadSubmissionError('먼저 문제 번호를 입력하세요.');
    return;
  }

  // 기다리는 사이 문제나 탭을 바꿨으면 늦게 온 응답을 버린다.
  const isStillWanted = () =>
    platformSelect.value === platform &&
    problemIdInput.value.trim() === reference &&
    document.getElementById('tab-review').classList.contains('active');

  setLoading(loadSubmissionButton, true);
  let submission;
  try {
    submission = await fetchLatestSubmission(platform, reference);
  } catch (e) {
    if (isStillWanted()) showLoadSubmissionError(e.message);
    return;
  } finally {
    setLoading(loadSubmissionButton, false);
  }
  if (!isStillWanted() || !confirmEditorOverwrite()) return;
  const {review, attemptCount} = submission;
  fillReviewForm(review, attemptCount, attemptCount); // 최신 회차 = attemptCount 회차
}

loadSubmissionButton.dataset.label = '지난 코드 불러오기';
loadSubmissionButton.dataset.loadingLabel = '불러오는 중...';
loadSubmissionButton.addEventListener('click', loadLatestSubmission);
