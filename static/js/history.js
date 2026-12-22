// 기록 탭 — 문제마다 한 줄로 접은 리뷰 기록 표. 여러 번 낸 문제는 줄을 펼치면 회차가 나온다.

// 세대 토큰 — 탭 전환·재리뷰 성공·메모 저장·필터 입력이 모두 목록을 다시 부른다.
let historyToken = 0;
// 현재 페이지·전체 개수. 목록은 서버가 걸러 주므로 클라이언트가 들고 있지 않는다.
let historyPage = 1;
let historyTotalCount = 0;
const HISTORY_PER_PAGE = APPLICATION_METADATA.page_sizes.default;
const FAVORITES_VIEW = 'favorites';
const HISTORY_COLUMN_COUNT = 8;
// 보고 있는 탭 — 판정 키, FAVORITES_VIEW, 전체면 ''.
let historyView = '';
// 통계의 태그 표에서 넘어온 태그 조건. 선택칸이 아니라 칩으로 보인다.
let historyTag = '';
// 펼쳐 둔 문제의 `platform:ref`. 메모를 저장해 목록을 다시 그려도 펼친 채로 둔다.
const expandedProblems = new Set();

const historyRows = document.getElementById('h-rows');

function buildHistoryQuery() {
  const tierKey = document.getElementById('h-tier').value;
  return buildListQuery({
    query: document.getElementById('h-search').value,
    platform: document.getElementById('h-platform').value,
    efficiency: historyView === FAVORITES_VIEW ? '' : historyView,
    favorites_only: historyView === FAVORITES_VIEW || '',
    tag: historyTag,
    sort: document.getElementById('h-sort').value,
    page: historyPage,
    per_page: HISTORY_PER_PAGE,
    // 난이도 그룹은 백준 전용이라 고르면 플랫폼도 백준으로 덮는다.
    ...getTierGroupParameters(tierKey),
  });
}

/** 검색 조건을 정해 기록 탭을 연다. 주지 않은 조건은 기본값으로 되돌린다. */
function openHistoryTab({
  efficiency = '',
  sort = APPLICATION_METADATA.review_sorts[0].value,
  platform = '',
  tag = '',
} = {}) {
  document.getElementById('h-search').value = '';
  document.getElementById('h-platform').value = platform;
  document.getElementById('h-tier').value = '';
  document.getElementById('h-sort').value = sort;
  historyView = efficiency;
  setHistoryTag(tag);
  activateTab('history');
}

function setHistoryTag(tag) {
  historyTag = tag;
  const chip = document.getElementById('h-tag');
  chip.innerHTML = `${escapeHtml(tag)}${buildIconHtml('close')}`;
  chip.setAttribute('aria-label', `태그 조건 ${tag} 지우기`);
  chip.classList.toggle('hidden', !tag);
}

/** 판정 탭. 개수는 판정과 즐겨찾기를 뺀 나머지 조건에 맞는 문제 수다. */
function renderHistoryViews(counts = {}) {
  const total = APPLICATION_METADATA.efficiencies.reduce(
    (sum, efficiency) => sum + (counts[efficiency.key] || 0),
    0
  );
  const views = [
    {key: '', label: '전체', count: total},
    ...APPLICATION_METADATA.efficiencies.map(({key, label}) => ({
      key,
      label,
      count: counts[key] || 0,
    })),
    {key: FAVORITES_VIEW, label: '즐겨찾기', count: counts.favorites || 0},
  ];
  const container = document.getElementById('history-views');
  const hadFocus = container.contains(document.activeElement);
  const buttons = views.map(view => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tab';
    button.textContent = `${view.label} ${view.count.toLocaleString()}`;
    button.addEventListener('click', () => {
      historyView = view.key;
      markActiveButton(buttons, button);
      loadHistory();
    });
    return button;
  });
  const activeButton =
    buttons[views.findIndex(view => view.key === historyView)];
  markActiveButton(buttons, activeButton);
  container.replaceChildren(...buttons);
  if (hadFocus) activeButton.focus();
}

async function loadHistory({keepPage = false} = {}) {
  const token = ++historyToken;
  if (!keepPage) {
    historyPage = 1;
    historyRows.innerHTML =
      '<div class="empty-note"><span class="spinner"></span> 불러오는 중...</div>';
  }

  try {
    const data = await fetchJsonOk(
      `/api/reviews/grouped?${buildHistoryQuery()}`,
      undefined,
      '기록을 불러오지 못했습니다.'
    );
    if (token !== historyToken) return;
    historyTotalCount = data.total || 0;
    const lastPage = Math.max(
      1,
      Math.ceil(historyTotalCount / HISTORY_PER_PAGE)
    );
    // 마지막 페이지의 하나 남은 문제가 목록에서 빠지면 보던 페이지가 없어진다.
    if (historyPage > lastPage) {
      historyPage = lastPage;
      return loadHistory({keepPage: true});
    }
    renderHistoryViews(data.counts);
    renderHistoryTable(data.problems || []);
    renderPager(
      document.getElementById('h-pager'),
      historyPage,
      lastPage,
      page => {
        historyPage = page;
        loadHistory({keepPage: true});
      }
    );
  } catch (e) {
    if (token !== historyToken) return;
    showError(historyRows, e.message);
  }
}

/** 조건이 하나라도 걸려 있는지 — "기록 없음" 과 "찾은 것 없음" 을 가른다. */
function hasHistoryFilter() {
  return (
    Boolean(historyTag || historyView) ||
    ['h-search', 'h-platform', 'h-tier'].some(
      id => document.getElementById(id).value
    )
  );
}

const getHistoryKey = problem =>
  `${problem.platform}:${problem.problem_reference}`;

function buildHistoryRowHtml(problem) {
  const favoriteHtml = problem.is_favorite
    ? `<span class="favorite-mark" role="img" aria-label="즐겨찾기">${buildIconHtml('star-on')}</span>`
    : '';
  const noteHtml = problem.note
    ? `<span class="cell-sub">${escapeHtml(problem.note)}</span>`
    : '';
  const isExpandable = problem.submission_count > 1;
  return `
    <tr class="is-clickable" data-key="${escapeHtml(getHistoryKey(problem))}" ${isExpandable ? 'aria-expanded="false"' : ''}>
      <td class="is-narrow">${buildLevelBadgeHtml(problem.platform, problem)}</td>
      <td class="is-narrow is-optional cell-muted">${escapeHtml(getProblemName(problem))}</td>
      <td class="cell-title">${favoriteHtml}${escapeHtml(problem.title)}${noteHtml}</td>
      <td class="is-optional cell-muted cell-tags">${escapeHtml((problem.tags || []).slice(0, 2).join(', '))}</td>
      <td class="is-narrow is-optional">${problem.submission_count}번</td>
      <td class="is-narrow">${buildEfficiencyHtml(problem.last_efficiency)}</td>
      <td class="is-optional cell-complexity">${escapeHtml(problem.complexity || '')}</td>
      <td class="is-narrow is-optional cell-muted">${escapeHtml(formatLocalDate(problem.last_submitted))}</td>
    </tr>`;
}

function renderHistoryTable(problems) {
  if (!problems.length) {
    historyRows.innerHTML = `<p class="empty-note">${
      hasHistoryFilter()
        ? '조건에 맞는 기록이 없습니다.'
        : '아직 리뷰 기록이 없습니다. 코드 리뷰에서 첫 리뷰를 받아 보세요.'
    }</p>`;
    return;
  }
  // 줄을 갈아 끼우면 포커스가 <body> 로 떨어진다 — 같은 문제가 남아 있으면 되돌린다.
  const focusedKey = historyRows.contains(document.activeElement)
    ? document.activeElement.dataset.key
    : undefined;
  historyRows.innerHTML = `
    <div class="table-scroll">
      <table class="table">
        <thead><tr>
          <th>난이도</th><th class="is-optional">번호</th><th>제목</th><th class="is-optional">태그</th>
          <th class="is-optional">제출</th><th>판정</th><th class="is-optional">시간복잡도</th><th class="is-optional">날짜</th>
        </tr></thead>
        <tbody>${problems.map(buildHistoryRowHtml).join('')}</tbody>
      </table>
    </div>`;
  historyRows.querySelectorAll('tr.is-clickable').forEach((row, i) => {
    const problem = problems[i];
    makeRowActivatable(row, () => {
      if (problem.submission_count > 1) toggleHistoryRounds(row, problem);
      else openReviewModal(problem.platform, problem.problem_reference);
    });
    if (row.dataset.key === focusedKey) row.focus();
    if (problem.submission_count > 1 && expandedProblems.has(row.dataset.key))
      toggleHistoryRounds(row, problem);
  });
}

/** 줄 아래에 회차를 펼치거나 접는다. 회차를 누르면 기록 창이 그 회차로 열린다. */
async function toggleHistoryRounds(row, problem) {
  const isOpen = row.getAttribute('aria-expanded') === 'true';
  row.setAttribute('aria-expanded', String(!isOpen));
  if (isOpen) {
    expandedProblems.delete(row.dataset.key);
    row.nextElementSibling.remove();
    return;
  }
  expandedProblems.add(row.dataset.key);
  const detailRow = document.createElement('tr');
  detailRow.className = 'detail-row';
  detailRow.innerHTML = `<td colspan="${HISTORY_COLUMN_COUNT}"><p class="hint">불러오는 중...</p></td>`;
  row.after(detailRow);
  const cell = detailRow.firstElementChild;
  try {
    const {reviews} = await fetchJsonOk(
      buildProblemUrl(
        '/api/reviews/problem',
        problem.platform,
        problem.problem_reference
      ),
      undefined,
      '회차를 불러오지 못했습니다.'
    );
    cell.innerHTML = `<div class="ledger">${buildLedgerHtml(reviews, -1)}</div>`;
    cell.querySelectorAll('.ledger-row').forEach((button, i) => {
      button.addEventListener('click', () =>
        openReviewModal(problem.platform, problem.problem_reference, i)
      );
    });
  } catch (e) {
    showError(cell, e.message);
  }
}

// 필터가 바뀌면 첫 페이지부터 다시 받는다. 입력마다 서버를 치지 않도록 묶는다.
const reloadFirstHistoryPage = debounce(() => {
  historyPage = 1;
  loadHistory({keepPage: true});
});
['h-search', 'h-platform', 'h-tier', 'h-sort'].forEach(id => {
  document.getElementById(id).addEventListener('input', reloadFirstHistoryPage);
});
document.getElementById('h-tag').addEventListener('click', () => {
  setHistoryTag('');
  // 칩이 사라지며 포커스가 <body> 로 떨어진다 — 검색칸으로 옮긴다.
  document.getElementById('h-search').focus();
  reloadFirstHistoryPage();
});
// 난이도 그룹은 백준 전용이다 — 다른 플랫폼을 고르면 풀고, 그룹을 고르면 플랫폼을 백준으로 맞춘다.
document.getElementById('h-platform').addEventListener('change', event => {
  if (event.target.value !== 'boj')
    document.getElementById('h-tier').value = '';
});
document.getElementById('h-tier').addEventListener('change', event => {
  if (event.target.value) document.getElementById('h-platform').value = 'boj';
});
renderHistoryViews();
