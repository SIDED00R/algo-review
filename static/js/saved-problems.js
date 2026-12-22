// 나중에 풀기 — 추천·테마 행의 담기 버튼. 담은 목록은 홈이 그리고, 리뷰한 문제는 서버가 목록에서 뺀다.

// 담긴 문제의 `platform:ref`. 목록을 읽기 전에는 비어 있다.
const savedProblemKeys = new Set();
// 조회 세대 — 목록을 읽는 사이에 담거나 뺀 것을 늦은 응답이 되돌리지 않게 한다.
let savedProblemsToken = 0;

function rememberSavedProblems(problems) {
  savedProblemsToken++;
  savedProblemKeys.clear();
  problems.forEach(problem =>
    savedProblemKeys.add(`${problem.platform}:${problem.problem_reference}`)
  );
  syncSaveButtons();
}

/** 같은 문제가 추천과 테마에 함께 떠 있을 수 있어 화면의 담기 버튼을 모두 맞춘다. */
function syncSaveButtons() {
  document.querySelectorAll('[data-save-problem]').forEach(syncSaveButton);
}

/** 문제 행(buildProblemRowHtml)에 넣는 담기 버튼. 글자는 bindSaveButtons 가 담긴 상태를 보고 채운다. */
function buildSaveButtonHtml(problem) {
  // 백준은 식별자가 곧 번호고, LeetCode 는 번호를 따로 갖는다. Codeforces 는 번호가 없다.
  const problemId = Number(problem.problem_id ?? problem.id) || 0;
  return `<button type="button" class="btn-ghost" data-save-problem="${problemId}"></button>`;
}

function getRowProblemKey(button) {
  const row = button.closest('.problem-row');
  return `${row.dataset.platform}:${row.dataset.ref}`;
}

function syncSaveButton(button) {
  const isSaved = savedProblemKeys.has(getRowProblemKey(button));
  button.textContent = isSaved ? '담음 ✓' : '나중에 풀기';
  button.setAttribute('aria-pressed', String(isSaved));
  button.title = isSaved ? '누르면 목록에서 뺍니다' : '홈의 목록에 담습니다';
}

async function toggleSavedProblem(button) {
  const {platform, ref, title, tier} = button.closest('.problem-row').dataset;
  const key = getRowProblemKey(button);
  const isSaved = savedProblemKeys.has(key);
  button.disabled = true;
  try {
    if (isSaved) await removeSavedProblem(platform, ref);
    else
      await postJson(
        '/api/saved-problems',
        {
          platform,
          problem_reference: ref,
          problem_id: Number(button.dataset.saveProblem),
          title,
          tier_name: tier,
        },
        '담지 못했습니다.'
      );
    savedProblemsToken++;
    if (isSaved) savedProblemKeys.delete(key);
    else savedProblemKeys.add(key);
    syncSaveButtons();
  } catch (e) {
    alert(e.message);
  } finally {
    button.disabled = false;
  }
}

function removeSavedProblem(platform, reference) {
  return fetchJsonOk(
    buildProblemUrl('/api/saved-problems', platform, reference),
    {method: 'DELETE'},
    '목록에서 빼지 못했습니다.'
  );
}

/** 컨테이너 안 담기 버튼을 배선한다. 아는 상태로 먼저 그리고, 서버의 목록을 읽어 맞춘다. */
async function bindSaveButtons(container) {
  const buttons = container.querySelectorAll('[data-save-problem]');
  buttons.forEach(button => {
    syncSaveButton(button);
    button.addEventListener('click', () => toggleSavedProblem(button));
  });
  const token = savedProblemsToken;
  try {
    const data = await fetchJsonOk('/api/saved-problems', undefined, '');
    if (token === savedProblemsToken) rememberSavedProblems(data.problems);
  } catch {
    // 담긴 표시만 비어 보인다. 누르면 담기는 그대로 동작한다.
  }
}
