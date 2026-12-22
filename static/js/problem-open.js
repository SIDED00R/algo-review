// 문제 바로 열기 — 홈 탭의 카드. ⌘K 팔레트(command-palette.js)도 같은 조회(lookupProblem)를 쓴다.
const openProblemPlatform = document.getElementById('open-problem-platform');
const openProblemReference = document.getElementById('open-problem-ref');
const openProblemHelp = document.getElementById('open-problem-help');
const openProblemButton = document.getElementById('open-problem-btn');
const openProblemMessage = document.getElementById('open-problem-msg');
openProblemButton.dataset.label = '뷰어로 열기';
openProblemButton.dataset.loadingLabel = '문제 찾는 중...';

// 플랫폼에 맞는 입력 규약 안내 — 코드 리뷰 탭(review.js)과 같은 플랫폼 표를 읽는다.
function syncOpenProblemInputUi() {
  const specification = getPlatformSpecification(openProblemPlatform.value);
  openProblemReference.placeholder = specification.placeholder;
  openProblemHelp.textContent = specification.help;
}

/** 입력(번호·slug·URL)을 서버가 정규 ref·제목·난이도로 푼다. 입력값을 그대로 ref 로 쓰면
 *  임시 저장 키·LeetCode 채점기·push 본문 매칭이 어긋난다. */
function lookupProblem(platform, reference) {
  const parameters = new URLSearchParams({platform, reference});
  return fetchJsonOk(
    `/api/problem/lookup?${parameters}`,
    undefined,
    '문제 조회 실패'
  );
}

// 조회 세대 — 입력칸 Enter 는 버튼 disabled 와 무관하게 조회를 다시 시작한다. 늦게 온 이전 응답이
// 새 문제를 덮는다(모달이 다시 열리며 에디터가 비워진다).
let openProblemToken = 0;

async function openProblemByReference() {
  const platform = openProblemPlatform.value;
  const reference = openProblemReference.value.trim();
  openProblemMessage.textContent = '';
  if (!reference) {
    openProblemMessage.textContent = '문제 번호를 입력하세요.';
    openProblemReference.focus();
    return;
  }
  const token = ++openProblemToken;
  setLoading(openProblemButton, true);
  try {
    const problem = await lookupProblem(platform, reference);
    if (token !== openProblemToken) return;
    // 기다리는 사이 다른 문제를 열었으면 그 뷰어를 새 문제로 바꾸지 않는다.
    const viewer = document.getElementById('problem-modal');
    if (!viewer.classList.contains('hidden')) return;
    openProblemModal(
      problem.platform,
      problem.problem_reference,
      problem.title,
      problem.tier_name
    );
  } catch (e) {
    if (token !== openProblemToken) return;
    openProblemMessage.textContent = e.message;
  } finally {
    if (token === openProblemToken) setLoading(openProblemButton, false);
  }
}

openProblemPlatform.addEventListener('change', syncOpenProblemInputUi);
openProblemButton.addEventListener('click', openProblemByReference);
openProblemReference.addEventListener('keydown', event => {
  if (event.key === 'Enter') openProblemByReference();
});
syncOpenProblemInputUi();
