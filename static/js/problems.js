// 문제 탭 — DB 에 모아 둔 세 사이트의 문제를 조건으로 거르고, 누르면 문제 풀이 창을 연다.
const PROBLEMS_PER_PAGE = APPLICATION_METADATA.page_sizes.default;
const PROBLEM_TAG_LIMIT = 3;

const problemsResult = document.getElementById('problems-result');
const randomProblemButton = document.getElementById('problems-random-btn');
randomProblemButton.dataset.label = '하나 뽑기';
randomProblemButton.dataset.loadingLabel = '뽑는 중...';

// 세대 토큰 — 조건을 연달아 바꾸면 늦게 온 응답이 새 목록을 덮는다.
let problemsToken = 0;
let problemsPage = 1;

const getProblemsField = name => document.getElementById(`problems-${name}`);

/** 사이트를 고르면 난이도와 태그의 선택지가 그 사이트의 것으로 바뀐다. 난이도는 사이트마다 눈금이 다르다. */
function fillProblemConditions() {
  const platform = getProblemsField('platform').value;
  const tagSelect = getProblemsField('tag');
  fillSelect(
    tagSelect,
    [{value: '', label: '모든 태그'}].concat(
      platform
        ? APPLICATION_METADATA.recommend_tags[platform]
        : APPLICATION_METADATA.problem_tags
    ),
    tagSelect.value
  );
  for (const [name, label] of [
    ['min', '최소 난이도'],
    ['max', '최대 난이도'],
  ]) {
    const select = getProblemsField(name);
    fillSelect(
      select,
      [{value: '', label}].concat(platform ? getLevelItems(platform) : [])
    );
    select.disabled = !platform;
  }
}

function readProblemConditions() {
  return {
    query: getProblemsField('search').value,
    platform: getProblemsField('platform').value,
    min: getProblemsField('min').value,
    max: getProblemsField('max').value,
    tag: getProblemsField('tag').value,
    status: getProblemsField('status').value,
  };
}

/** 조건을 정해 문제 탭을 연다. 주지 않은 조건은 비운다. */
function openProblemsTab({query = '', platform = '', tag = ''} = {}) {
  getProblemsField('search').value = query;
  getProblemsField('platform').value = platform;
  getProblemsField('status').value = '';
  fillProblemConditions();
  getProblemsField('tag').value = tag;
  problemsPage = 1;
  activateTab('problems');
}

async function loadProblems() {
  const token = ++problemsToken;
  const conditions = readProblemConditions();
  if (!problemsResult.children.length) {
    problemsResult.innerHTML =
      '<p class="empty-note"><span class="spinner"></span> 불러오는 중...</p>';
  }
  let data;
  try {
    data = await fetchJsonOk(
      `/api/problems?${buildListQuery({...conditions, page: problemsPage, per_page: PROBLEMS_PER_PAGE})}`,
      undefined,
      '문제를 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== problemsToken) return;
    showError(problemsResult, e.message);
    return;
  }
  if (token !== problemsToken) return;
  const lastPage = Math.max(1, Math.ceil(data.total / PROBLEMS_PER_PAGE));
  // 마지막 쪽의 하나 남은 문제가 조건에서 빠지면 보던 쪽이 없어진다.
  if (problemsPage > lastPage) {
    problemsPage = lastPage;
    return loadProblems();
  }
  getProblemsField('count').textContent = buildProblemsCountText(data);
  renderProblemsTable(data.problems, Object.values(conditions).some(Boolean));
  renderPager(getProblemsField('pager'), problemsPage, lastPage, page => {
    problemsPage = page;
    loadProblems();
    window.scrollTo(0, 0);
  });
}

function buildProblemsCountText({
  total: totalCount,
  solved_total: solvedCount,
}) {
  const solvedText = solvedCount
    ? `, 그중 ${solvedCount.toLocaleString()}문제 풂`
    : '';
  return `${totalCount.toLocaleString()}문제${solvedText}`;
}

/** 내 기록 칸 — 리뷰한 문제는 최근 판정, 가져오기만 한 문제는 푼 문제로 보인다. */
function buildProblemRecordHtml(problem) {
  if (problem.efficiency) return buildEfficiencyHtml(problem.efficiency);
  return problem.is_solved ? '풂' : '';
}

function buildProblemRowHtml(problem) {
  return `
    <tr class="is-clickable" ${buildProblemAttributes(problem.platform, problem)}>
      <td class="is-narrow">${buildLevelBadgeHtml(problem.platform, problem)}</td>
      <td class="is-narrow is-optional cell-muted">${escapeHtml(getProblemName(problem))}</td>
      <td class="cell-title">${escapeHtml(problem.title)}</td>
      <td class="is-optional cell-muted">${escapeHtml(problem.tags.slice(0, PROBLEM_TAG_LIMIT).join(', '))}</td>
      <td class="is-narrow">${buildProblemRecordHtml(problem)}</td>
      <td class="is-narrow">
        <span class="row-actions">
          ${buildSaveButtonHtml(problem)}
          <button type="button" class="btn-ghost" aria-label="${escapeHtml(problem.title)} 풀기">풀기</button>
        </span>
      </td>
    </tr>`;
}

function renderProblemsTable(problems, hasCondition) {
  if (!problems.length) {
    problemsResult.innerHTML = `<p class="empty-note">${
      hasCondition
        ? '조건에 맞는 문제가 없습니다.'
        : '문제 목록을 모으고 있습니다. 잠시 뒤에 다시 열어 주세요.'
    }</p>`;
    return;
  }
  problemsResult.innerHTML = `
    <div class="table-scroll">
      <table class="table">
        <thead><tr>
          <th>난이도</th><th class="is-optional">번호</th><th>제목</th><th class="is-optional">태그</th>
          <th>내 기록</th><th><span class="visually-hidden">저장과 풀기</span></th>
        </tr></thead>
        <tbody>${problems.map(buildProblemRowHtml).join('')}</tbody>
      </table>
    </div>`;
  problemsResult.querySelectorAll('tbody tr').forEach(row => {
    const {platform, reference, title, tier} = row.dataset;
    row.addEventListener('click', event => {
      if (event.target.closest('[data-save-problem]')) return;
      openProblemModal(platform, reference, title, tier);
    });
  });
  bindSaveButtons(problemsResult);
}

/** 조건이 바뀌면 첫 쪽부터 다시 본다. */
function reloadProblems() {
  problemsPage = 1;
  loadProblems();
}

async function openRandomProblem() {
  setLoading(randomProblemButton, true);
  let problem;
  try {
    problem = await fetchJsonOk(
      `/api/problems/random?${buildListQuery(readProblemConditions())}`,
      undefined,
      '문제를 뽑지 못했습니다.'
    );
  } catch (e) {
    alert(e.message);
    return;
  } finally {
    setLoading(randomProblemButton, false);
  }
  // 기다리는 사이 다른 문제를 열었거나 다른 화면으로 옮겼으면 버린다.
  if (
    !document.getElementById('tab-problems').classList.contains('active') ||
    !document.getElementById('problem-modal').classList.contains('hidden')
  ) {
    return;
  }
  openProblemModal(
    problem.platform,
    problem.problem_reference,
    problem.title,
    problem.tier_name
  );
}

/** 확인한 지 일주일이 지난 사이트의 새 문제를 서버가 읽어 온다. 앱을 열 때 한 번 부른다. */
async function updateProblemCatalog() {
  let data;
  try {
    data = await postJson('/api/problems/update', {}, '');
  } catch {
    // 지금 가진 목록으로 그대로 쓸 수 있다. 서버가 십 분 뒤부터 다시 읽는다.
    return;
  }
  const hasNewProblem = Object.values(data.added_counts).some(Boolean);
  if (
    hasNewProblem &&
    document.getElementById('tab-problems').classList.contains('active')
  ) {
    loadProblems();
  }
}

// 최소가 최대보다 커지면 반대쪽을 맞춘다 — 서버는 그런 요청을 400 으로 돌려준다.
function changeProblemRange(end) {
  const minSelect = getProblemsField('min');
  const maxSelect = getProblemsField('max');
  if (
    minSelect.value &&
    maxSelect.value &&
    Number(minSelect.value) > Number(maxSelect.value)
  ) {
    if (end === 'min') maxSelect.value = minSelect.value;
    else minSelect.value = maxSelect.value;
  }
  reloadProblems();
}

fillProblemConditions();
getProblemsField('search').addEventListener('input', debounce(reloadProblems));
getProblemsField('platform').addEventListener('change', () => {
  fillProblemConditions();
  reloadProblems();
});
getProblemsField('min').addEventListener('change', () =>
  changeProblemRange('min')
);
getProblemsField('max').addEventListener('change', () =>
  changeProblemRange('max')
);
getProblemsField('tag').addEventListener('change', reloadProblems);
getProblemsField('status').addEventListener('change', reloadProblems);
randomProblemButton.addEventListener('click', openRandomProblem);
document
  .getElementById('problems-saved-btn')
  .addEventListener('click', () => openSavedProblems());
document
  .getElementById('problems-recommend-btn')
  .addEventListener('click', () => openRecommendations());
updateProblemCatalog();
