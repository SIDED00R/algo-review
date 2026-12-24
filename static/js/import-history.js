// 가져온 문제 표 — 찾기, 코드 보기, 하나씩 또는 골라서 한꺼번에 AI 리뷰받기.

// 리뷰 하나가 오래 걸려 한꺼번에 고를 수 있는 개수를 막는다.
const BULK_REVIEW_LIMIT = 5;
const IMPORT_COLUMN_COUNT = 7;

// 요청 세대 토큰 — 탭 전환과 가져오기 3종 완료에서 불려 겹쳐 실행된다.
let importToken = 0;

// 진행 중인 AI 리뷰의 `platform-reference` 집합. 진행 중 상태를 버튼 노드에만 두면 검색·정렬·
// 페이지 이동이 목록을 innerHTML 로 교체할 때 사라져, 같은 문제에 유료 호출이 두 번 나간다.
const reviewingKeys = new Set();

// 한꺼번에 AI 리뷰할 문제의 `platform-reference`. 페이지를 넘겨도 남는다.
const selectedImportKeys = new Set();
let isBulkReviewing = false;

// 거르기·정렬·쪽 나누기는 서버가 한다. 화면은 보고 있는 쪽만 받는다.
let importPage = 1;

// 한 쪽 개수는 선택칸에서만 읽는다. 요청과 마지막 쪽 계산이 같은 값을 써야 한다.
const getImportPageSize = () =>
  Number(document.getElementById('import-per-page').value);

function buildImportQuery() {
  const tierKey = document.getElementById('import-tier-filter').value;
  return buildListQuery({
    query: document.getElementById('import-search').value,
    platform: document.getElementById('import-platform-filter').value,
    sort: document.getElementById('import-sort').value,
    page: importPage,
    per_page: getImportPageSize(),
    // 이 결과의 platform 이 위의 platform 을 덮어야 해 맨 뒤에 편다.
    ...getTierGroupParameters(tierKey),
  });
}

function hasImportFilter() {
  return ['import-search', 'import-platform-filter', 'import-tier-filter'].some(
    id => document.getElementById(id).value
  );
}

/** 목록을 첫 쪽부터 받는다. */
async function loadImportedHistory() {
  importPage = 1;
  renderImportShell(document.getElementById('import-history-list'));
  await refreshImportList();
}

/** 조건 줄과 목록 자리를 한 번만 만든다. 다시 만들면 다른 탭에 다녀올 때 고른 조건이 풀린다. */
function renderImportShell(list) {
  if (list.firstElementChild) return;
  list.innerHTML = `
    <div class="card is-flush">
      <div class="toolbar">
        <h2>가져온 문제 <span id="import-count" class="number"></span></h2>
        <div class="search-field">
          ${buildIconHtml('search')}
          <input id="import-search" type="text" autocomplete="off" placeholder="제목이나 번호로 찾기" aria-label="가져온 문제 찾기" />
        </div>
        <select id="import-platform-filter" data-options="platform-filter" aria-label="사이트"></select>
        <select id="import-tier-filter" data-options="tier-filter" aria-label="난이도"></select>
        <select id="import-sort" data-options="import-sorts" aria-label="정렬"></select>
        <select id="import-per-page" data-options="page-sizes" aria-label="한 쪽에 보일 개수"></select>
        <button type="button" id="import-bulk-btn" class="btn-secondary"></button>
      </div>
      <p id="import-bulk-msg" class="editor-notice" aria-live="polite"></p>
      <div id="import-rows"></div>
    </div>
    <div id="import-pager" class="pager"></div>`;
  fillDataOptions(list);
  linkTierFilter(
    document.getElementById('import-platform-filter'),
    document.getElementById('import-tier-filter')
  );
  document
    .getElementById('import-bulk-btn')
    .addEventListener('click', reviewSelectedProblems);
  bindImportFilterReload();
}

// 필터가 바뀌면 첫 페이지부터 다시 받는다. 입력마다 서버를 치지 않도록 묶는다.
function bindImportFilterReload() {
  const reloadFirstPage = debounce(() => {
    importPage = 1;
    refreshImportList();
  });
  [
    'import-search',
    'import-platform-filter',
    'import-tier-filter',
    'import-sort',
    'import-per-page',
  ].forEach(id =>
    document.getElementById(id).addEventListener('input', reloadFirstPage)
  );
}

/** 보던 쪽을 다시 받는다. 목록 자리가 없으면 아무것도 하지 않는다. */
async function refreshImportList() {
  const token = ++importToken;
  const container = document.getElementById('import-rows');
  if (!container) return;

  let data;
  try {
    data = await fetchJsonOk(
      `/api/solved-history?${buildImportQuery()}`,
      undefined,
      '가져온 문제를 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== importToken) return;
    showError(container, e.message);
    return;
  }
  if (token !== importToken) return;

  const lastPage = Math.max(1, Math.ceil(data.total / getImportPageSize()));
  // 마지막 페이지의 문제를 다 리뷰하면 보던 페이지가 없어진다.
  if (importPage > lastPage) {
    importPage = lastPage;
    return refreshImportList();
  }
  document.getElementById('import-count').textContent =
    data.total.toLocaleString();
  renderImportTable(container, data.problems);
  renderPager(
    document.getElementById('import-pager'),
    importPage,
    lastPage,
    page => {
      importPage = page;
      refreshImportList();
    }
  );
}

const getImportKey = problem =>
  `${problem.platform}-${problem.problem_reference}`;

/** `platform-reference` → [platform, reference]. reference(LeetCode slug)에도 하이픈이 있어 첫 하이픈에서만 가른다. */
function splitImportKey(key) {
  const separatorIndex = key.indexOf('-');
  return [key.slice(0, separatorIndex), key.slice(separatorIndex + 1)];
}

function buildImportActionsHtml(problem, key) {
  if (!problem.has_code) return '<span class="hint">코드 없음</span>';
  return `<span class="row-actions">
    <button type="button" class="btn-ghost is-quiet" data-view-code aria-expanded="false">코드 보기</button>
    <button type="button" class="btn-ghost" data-review-import ${reviewingKeys.has(key) ? 'disabled' : ''}>AI 리뷰</button></span>`;
}

function buildImportRowHtml(problem) {
  const key = getImportKey(problem);
  const dateText = problem.solved_at
    ? formatLocalDate(problem.solved_at)
    : `${formatLocalDate(problem.imported_at)} 가져옴`;
  return `
    <tr data-key="${escapeHtml(key)}">
      <td class="is-narrow">
        <input type="checkbox" class="import-select" aria-label="${escapeHtml(problem.title)} 고르기"
          ${problem.has_code ? '' : 'data-no-code'} ${selectedImportKeys.has(key) ? 'checked' : ''} />
      </td>
      <td class="is-narrow">${buildLevelBadgeHtml(problem.platform, problem)}</td>
      <td class="is-narrow is-optional cell-muted">${escapeHtml(getProblemName(problem))}</td>
      <td class="cell-title"><a href="${escapeHtml(getProblemUrl(problem))}" target="_blank" rel="noopener noreferrer">${escapeHtml(problem.title)}</a></td>
      <td class="is-optional cell-muted">${escapeHtml(problem.language || '')}</td>
      <td class="is-narrow is-optional cell-muted">${escapeHtml(dateText)}</td>
      <td class="is-narrow is-end">${buildImportActionsHtml(problem, key)}</td>
    </tr>`;
}

function renderImportTable(container, problems) {
  if (!problems.length) {
    container.innerHTML = `<p class="empty-note">${
      hasImportFilter()
        ? '조건에 맞는 문제가 없습니다.'
        : '가져온 문제가 없습니다. 위에서 계정을 적고 가져오기를 누르세요.'
    }</p>`;
    syncBulkReviewControls();
    return;
  }

  container.innerHTML = `
    <div class="table-scroll">
      <table class="table">
        <thead><tr>
          <th><span class="visually-hidden">고르기</span></th><th>난이도</th><th class="is-optional">번호</th><th>제목</th>
          <th class="is-optional">언어</th><th class="is-optional">날짜</th><th><span class="visually-hidden">할 일</span></th>
        </tr></thead>
        <tbody>${problems.map(buildImportRowHtml).join('')}</tbody>
      </table>
    </div>`;

  container.querySelectorAll('tr[data-key]').forEach(bindImportRow);
  syncBulkReviewControls();
}

function bindImportRow(row) {
  const {key} = row.dataset;
  row
    .querySelector('[data-view-code]')
    ?.addEventListener('click', event =>
      toggleImportedCode(row, key, event.currentTarget)
    );
  row
    .querySelector('[data-review-import]')
    ?.addEventListener('click', event =>
      requestImportedReview(event.currentTarget, key)
    );
  row.querySelector('.import-select').addEventListener('change', event => {
    if (event.target.checked) selectedImportKeys.add(key);
    else selectedImportKeys.delete(key);
    syncBulkReviewControls();
  });
}

/** 고른 개수에 맞춰 버튼 글자와 체크박스를 맞춘다. 다 골랐으면 고르지 않은 칸을 잠근다. */
function syncBulkReviewControls() {
  const count = selectedImportKeys.size;
  const button = document.getElementById('import-bulk-btn');
  button.textContent = count
    ? `고른 ${count}문제 리뷰받기`
    : '고른 문제 리뷰받기';
  button.title = `한 번에 ${BULK_REVIEW_LIMIT}문제까지 고를 수 있습니다`;
  button.disabled = isBulkReviewing || count === 0;
  document.querySelectorAll('.import-select').forEach(checkbox => {
    const isFull = count >= BULK_REVIEW_LIMIT && !checkbox.checked;
    checkbox.disabled =
      isBulkReviewing || isFull || 'noCode' in checkbox.dataset;
  });
}

function showBulkReviewMessage(text) {
  document.getElementById('import-bulk-msg').textContent = text;
}

/** 고른 문제를 하나씩 리뷰한다. 실패한 문제는 고른 채로 남겨 다시 할 수 있게 한다. */
async function reviewSelectedProblems() {
  const keys = [...selectedImportKeys];
  const failures = [];
  isBulkReviewing = true;
  for (const [i, key] of keys.entries()) {
    showBulkReviewMessage(
      `${keys.length}문제 중 ${i + 1}번째를 리뷰하고 있습니다. 한 문제에 10~20초 걸립니다.`
    );
    syncBulkReviewControls();
    try {
      await reviewImportedProblem(key);
    } catch (e) {
      failures.push(`${splitImportKey(key)[1]}: ${e.message}`);
    }
    await refreshImportList();
  }
  isBulkReviewing = false;
  syncBulkReviewControls();
  const successCount = keys.length - failures.length;
  showBulkReviewMessage(
    [`${successCount}문제 리뷰를 마쳤습니다.`, ...failures].join(' ')
  );
}

/** 줄 아래에 저장된 코드를 펼치거나 접는다. */
async function toggleImportedCode(row, key, button) {
  const isOpen = button.getAttribute('aria-expanded') === 'true';
  button.setAttribute('aria-expanded', String(!isOpen));
  button.textContent = isOpen ? '코드 보기' : '코드 닫기';
  if (isOpen) {
    row.nextElementSibling.remove();
    return;
  }
  const detailRow = document.createElement('tr');
  detailRow.className = 'detail-row';
  detailRow.innerHTML = `<td colspan="${IMPORT_COLUMN_COUNT}"><p class="hint">불러오는 중...</p></td>`;
  row.after(detailRow);
  const cell = detailRow.firstElementChild;
  let code;
  try {
    ({code} = await fetchJsonOk(
      buildProblemUrl('/api/solved-history', ...splitImportKey(key)),
      undefined,
      '코드를 불러오지 못했습니다.'
    ));
  } catch (e) {
    showError(cell, e.message);
    return;
  }
  cell.innerHTML = `<pre class="code-block">${escapeHtml(code)}</pre>`;
}

/** 가져온 기록 하나를 리뷰한다. 성공하면 고른 표시도 지운다. 이미 리뷰 중이면 오류로 알린다. */
async function reviewImportedProblem(key) {
  if (reviewingKeys.has(key)) throw new Error('이미 리뷰 중입니다.');
  reviewingKeys.add(key);
  try {
    await fetchJsonOk(
      buildProblemUrl('/api/review-imported', ...splitImportKey(key)),
      {method: 'POST'},
      '리뷰를 받지 못했습니다.'
    );
  } finally {
    reviewingKeys.delete(key);
  }
  selectedImportKeys.delete(key);
}

/** 줄의 'AI 리뷰' 버튼. 끝나면 보고 있는 쪽을 서버에서 다시 받아 목록과 개수를 맞춘다. */
async function requestImportedReview(button, key) {
  button.disabled = true;
  button.innerHTML = '<span class="spinner"></span> 리뷰 중';
  let errorMessage = '';
  try {
    await reviewImportedProblem(key);
  } catch (e) {
    errorMessage = e.message;
  }
  await refreshImportList();
  if (errorMessage) alert(errorMessage);
}
