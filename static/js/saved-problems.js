// 저장한 문제(나중에 풀기) — 추천 카드·문제 목록·문제 풀이 창의 저장 버튼. 저장한 목록은 추천 탭이 그리고,
// 리뷰한 문제는 서버가 목록에서 뺀다.

// 저장된 문제의 `platform:reference`. 목록을 읽기 전에는 비어 있다.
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

/** 같은 문제가 여러 화면에 함께 떠 있을 수 있어 저장 버튼을 모두 맞춘다. */
function syncSaveButtons() {
  document.querySelectorAll('[data-save-problem]').forEach(syncSaveButton);
}

/** 문제 요소(buildProblemAttributes) 안에 넣는 저장 버튼. 아이콘은 bindSaveButtons 가 저장된 상태를 보고 채운다. */
function buildSaveButtonHtml(problem) {
  return `<button type="button" class="icon-button" data-save-problem="${Number(problem.problem_id) || 0}"></button>`;
}

const findSaveButtonProblem = button =>
  button.closest('[data-platform][data-reference]').dataset;

const getSaveButtonKey = button => {
  const {platform, reference} = findSaveButtonProblem(button);
  return `${platform}:${reference}`;
};

function syncSaveButton(button) {
  const isSaved = savedProblemKeys.has(getSaveButtonKey(button));
  const label = isSaved ? '저장한 문제에서 빼기' : '나중에 풀 문제로 저장';
  button.innerHTML = buildIconHtml(isSaved ? 'bookmark-on' : 'bookmark');
  button.setAttribute('aria-pressed', String(isSaved));
  button.setAttribute('aria-label', label);
  button.title = label;
}

async function toggleSavedProblem(button) {
  const {platform, reference, title, tier} = findSaveButtonProblem(button);
  const key = getSaveButtonKey(button);
  const isSaved = savedProblemKeys.has(key);
  button.disabled = true;
  try {
    if (isSaved) await removeSavedProblem(platform, reference);
    else {
      await postJson(
        '/api/saved-problems',
        {
          platform,
          problem_reference: reference,
          problem_id: Number(button.dataset.saveProblem),
          title,
          tier_name: tier,
        },
        '저장하지 못했습니다.'
      );
    }
  } catch (e) {
    alert(e.message);
    return;
  } finally {
    button.disabled = false;
  }
  savedProblemsToken++;
  if (isSaved) savedProblemKeys.delete(key);
  else savedProblemKeys.add(key);
  syncSaveButtons();
  // 추천 탭의 '저장한 문제' 개수와 목록이 듣는다.
  document.dispatchEvent(new CustomEvent('saved-problems-changed'));
}

function removeSavedProblem(platform, reference) {
  return fetchJsonOk(
    buildProblemUrl('/api/saved-problems', platform, reference),
    {method: 'DELETE'},
    '목록에서 빼지 못했습니다.'
  );
}

/** 컨테이너 안 저장 버튼을 배선한다. 아는 상태로 먼저 그리고, 서버의 목록을 읽어 맞춘다. */
async function bindSaveButtons(container) {
  const buttons = container.querySelectorAll('[data-save-problem]');
  buttons.forEach(button => {
    syncSaveButton(button);
    button.addEventListener('click', () => toggleSavedProblem(button));
  });
  const token = savedProblemsToken;
  let data;
  try {
    data = await fetchJsonOk('/api/saved-problems', undefined, '');
  } catch {
    // 저장된 표시만 비어 보인다. 누르면 저장은 그대로 동작한다.
    return;
  }
  if (token === savedProblemsToken) rememberSavedProblems(data.problems);
}
