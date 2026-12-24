// 코드 리뷰 탭의 예제 실행 — 리뷰를 받기 전에 문제의 공개 예제를 돌려 본다. 판정과 그리기는 문제 뷰어와 같다
// (viewer-samples.js 의 runSampleCase, LeetCode 는 leetcode-judge.js 의 renderLeetcodeRun).
const reviewRunButton = document.getElementById('review-run-btn');
const reviewRunResult = document.getElementById('review-run-result');
reviewRunButton.dataset.label = '예제 실행';
reviewRunButton.dataset.loadingLabel = '실행 중...';

// 실행 세대 — 실행 중에 문제나 플랫폼을 바꾸면 늦은 결과를 버린다.
let reviewRunToken = 0;

/** 리뷰 언어 이름(Python 3)에 맞는 실행 언어 값(python3). 이 앱이 실행하지 못하는 언어면 undefined. */
function findRunLanguage(reviewLanguage) {
  return APPLICATION_METADATA.run_languages.find(
    language => language.review_language === reviewLanguage
  )?.value;
}

/** 실행할 수 없는 입력이면 그 안내 문구, 실행할 수 있으면 ''. */
function findRunInputError(payload, problemInput) {
  const inputError = findReviewInputError(problemInput, payload);
  if (inputError) return inputError;
  if (!findRunLanguage(payload.language)) {
    return `${payload.language} 코드는 예제를 실행할 수 없습니다. 리뷰는 받을 수 있습니다.`;
  }
  if (
    payload.platform !== 'leetcode' &&
    isSqlRunLanguage(findRunLanguage(payload.language))
  ) {
    return 'SQL 은 LeetCode 문제에서만 실행할 수 있습니다.';
  }
  return '';
}

/** 예제를 차례로 돌리며 결과를 붙인다. 세대가 바뀌면 멈춘다. */
async function runReviewCases(samples, code, language, token) {
  reviewRunResult.innerHTML = '';
  for (const [i, sample] of samples.entries()) {
    reviewRunResult.insertAdjacentHTML(
      'beforeend',
      `<div class="test-case pending"><span class="spinner spinner-sm"></span> 예제 ${i + 1} 실행 중...</div>`
    );
    const {html} = await runSampleCase(sample, `예제 ${i + 1}`, code, language);
    if (token !== reviewRunToken) return;
    reviewRunResult.lastElementChild.outerHTML = html;
  }
}

async function runReviewLeetcodeCases(samples, payload, reference, token) {
  const result = await postJson(
    '/api/leetcode/run',
    {
      problem_reference: reference,
      language: findRunLanguage(payload.language),
      code: payload.code,
      cases: samples.map(sample => sample.input),
    },
    '예제 실행 실패'
  );
  if (token !== reviewRunToken) return;
  reviewRunResult.innerHTML = renderLeetcodeRun(result, samples.length);
}

/** 번호 칸에 적은 문제의 공개 예제와 식별자. 칸에는 문제 주소나 LeetCode 번호도 들어가 서버가 푼 식별자로 찾는다. */
async function fetchReviewSamples(platform) {
  const {problem_reference: reference} = await lookupProblem(
    platform,
    problemIdInput.value.trim()
  );
  const {samples} = await fetchJsonOk(
    `/api/problem/samples?${buildListQuery({platform, reference})}`,
    undefined,
    '예제를 가져오지 못했습니다.'
  );
  return {samples, reference};
}

async function runReviewSamples() {
  const payload = readReviewPayload();
  const inputError = findRunInputError(payload, problemIdInput.value.trim());
  if (inputError) {
    showError(reviewRunResult, inputError);
    return;
  }
  const token = ++reviewRunToken;
  setLoading(reviewRunButton, true);
  reviewRunResult.innerHTML =
    '<div class="test-case pending"><span class="spinner spinner-sm"></span> 예제를 가져오는 중...</div>';
  try {
    const {samples, reference} = await fetchReviewSamples(payload.platform);
    if (token !== reviewRunToken) return;
    if (!samples.length) throw new Error('이 문제는 공개 예제가 없습니다.');
    if (payload.platform === 'leetcode') {
      await runReviewLeetcodeCases(samples, payload, reference, token);
    } else {
      await runReviewCases(
        samples,
        payload.code,
        findRunLanguage(payload.language),
        token
      );
    }
  } catch (e) {
    if (token === reviewRunToken) showError(reviewRunResult, e.message);
  } finally {
    if (token === reviewRunToken) setLoading(reviewRunButton, false);
  }
}

/** 다른 문제로 바꾸면 앞 문제의 실행 결과를 지운다. */
function resetReviewRun() {
  reviewRunToken++;
  reviewRunResult.innerHTML = '';
  setLoading(reviewRunButton, false);
}

reviewRunButton.addEventListener('click', runReviewSamples);
