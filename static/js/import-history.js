// 요청 세대 토큰 — 탭 전환과 가져오기 3종 완료에서 불려 겹쳐 실행된다.
let importToken = 0;

// 진행 중인 AI 리뷰의 `platform-ref` 집합. 진행 중 상태를 버튼 노드에만 두면 검색·정렬·
// 페이지 이동이 목록을 innerHTML 로 교체할 때 사라져, 같은 문제에 유료 호출이 두 번 나간다.
const reviewingKeys = new Set();

// 한꺼번에 AI 리뷰할 문제의 `platform-ref`. 페이지를 넘겨도 남는다. 리뷰 하나가 10~20초라 개수를 막는다.
const BULK_REVIEW_LIMIT = 5;
const selectedImportKeys = new Set();
let isBulkReviewing = false;

// 목록은 서버가 걸러 준다 — 전 행을 받아 클라이언트에서 거르면 응답이 기록 수에 비례해
// 자라고, 그 스냅샷을 잡은 클로저가 늦게 끝나 화면을 되돌린다.
let importPage = 1;
let importTotalCount = 0;

// per_page 는 DOM select 가 정본이다 — 별도 변수를 두면 change 핸들러가 대입을 놓칠 때
// 요청 페이지 수와 총 페이지 계산이 서로 다른 값을 본다.
function getImportPageSize() {
  return (
    Number(document.getElementById('import-per-page')?.value) ||
    APPLICATION_METADATA.page_sizes.default
  );
}

function buildImportQuery() {
  const tierKey = document.getElementById('import-tier-filter')?.value || '';
  const parameters = {
    query: document.getElementById('import-search')?.value || '',
    sort:
      document.getElementById('import-sort')?.value ||
      APPLICATION_METADATA.import_sorts[0].value,
    page: importPage,
    per_page: getImportPageSize(),
    ...getTierGroupParameters(tierKey),
  };
  // 난이도 그룹은 BOJ 전용이라 platform 을 고정한다 — 그때는 플랫폼 필터가 덮지 않는다.
  if (!parameters.platform) {
    parameters.platform =
      document.getElementById('import-platform-filter')?.value || '';
  }
  return buildListQuery(parameters);
}

function hasImportFilter() {
  return ['import-search', 'import-platform-filter', 'import-tier-filter'].some(
    id => document.getElementById(id)?.value || ''
  );
}

async function loadImportedHistory() {
  const list = document.getElementById('import-history-list');
  if (!list) return;
  importPage = 1;
  renderImportShell(list);
  await refreshImportList();
}

function renderImportShell(list) {
  list.innerHTML = `
    <div class="card">
      <div class="toolbar">
        <h3 class="section-title section-title-flush">
          가져온 풀이 기록 (<span id="import-count">0</span>개)
        </h3>
        <input id="import-search" class="input filter-grow" type="text" aria-label="가져온 기록 검색"
               placeholder="문제번호 또는 제목 검색..." />
        <select id="import-platform-filter" class="select filter-fixed" data-options="platform-filter"
                aria-label="플랫폼 필터"></select>
        <select id="import-tier-filter" class="select filter-fixed" data-options="tier-filter"
                aria-label="난이도 필터"></select>
        <select id="import-per-page" class="select filter-fixed" data-options="page-sizes"
                aria-label="페이지당 개수"></select>
        <select id="import-sort" class="select filter-fixed" data-options="import-sorts" aria-label="정렬"></select>
      </div>
      <div class="toolbar">
        <button type="button" id="import-bulk-btn" class="btn-secondary btn-sm"></button>
        <span id="import-bulk-msg" class="hint" aria-live="polite">코드가 있는 문제를 골라 한꺼번에 리뷰받습니다.</span>
      </div>
      <div id="import-cards"></div>
      <div id="import-pager" class="pager"></div>
    </div>`;
  fillDataOptions(list);
  document
    .getElementById('import-bulk-btn')
    .addEventListener('click', reviewSelectedProblems);
  syncBulkReviewControls();

  // 필터가 바뀌면 첫 페이지부터 다시 받는다. 입력마다 서버를 치지 않도록 묶는다.
  const reloadFirstPage = debounce(() => {
    importPage = 1;
    refreshImportList();
  });
  [
    'import-search',
    'import-platform-filter',
    'import-tier-filter',
    'import-sort',
  ].forEach(id =>
    document.getElementById(id).addEventListener('input', reloadFirstPage)
  );
  document.getElementById('import-per-page').addEventListener('change', () => {
    importPage = 1;
    refreshImportList();
  });
}

async function refreshImportList() {
  const token = ++importToken;
  const container = document.getElementById('import-cards');
  if (!container) return;

  let data;
  try {
    data = await fetchJsonOk(
      `/api/solved-history?${buildImportQuery()}`,
      undefined,
      '가져온 기록 로딩 실패'
    );
  } catch (e) {
    if (token !== importToken) return;
    container.innerHTML = `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
    return;
  }
  if (token !== importToken) return;

  importTotalCount = data.total || 0;
  const lastPage = Math.max(
    1,
    Math.ceil(importTotalCount / getImportPageSize())
  );
  // 마지막 페이지의 문제를 다 리뷰하면 보던 페이지가 없어진다.
  if (importPage > lastPage) {
    importPage = lastPage;
    return refreshImportList();
  }
  document.getElementById('import-count').textContent = importTotalCount;
  renderImportCards(container, data.problems || []);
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

function buildImportActionButtonsHtml(problem, cardKey) {
  if (!problem.has_code) return `<span class="hint">코드 없음</span>`;
  const platform = escapeHtml(problem.platform || 'boj');
  const problemReference = escapeHtml(
    problem.problem_reference || problem.problem_id
  );
  return `<button class="btn-sm btn-code btn-view-code" data-platform="${platform}" data-problem-ref="${problemReference}" data-box-key="${escapeHtml(cardKey)}">코드 보기</button>
         <button class="btn-sm btn-ai btn-review-imported" data-platform="${platform}" data-problem-ref="${problemReference}"${reviewingKeys.has(cardKey) ? ' disabled' : ''}>AI 리뷰</button>`;
}

function buildImportCardHtml(problem) {
  const badgeClass = getDifficultyClass(problem.platform, problem.tier);
  const cardKey = `${problem.platform || 'boj'}-${problem.problem_reference || problem.problem_id}`;
  const platformLabel = getPlatformSpecification(problem.platform).label;
  const dateText = problem.solved_at
    ? `${formatLocalDate(problem.solved_at)} 풀이`
    : `${formatLocalDate(problem.imported_at)} 가져옴`;
  return `
      <div class="row row-static">
        <input type="checkbox" class="import-select" data-key="${escapeHtml(cardKey)}"
          aria-label="${escapeHtml(problem.title)} 고르기"
          ${problem.has_code ? '' : 'data-no-code'}${selectedImportKeys.has(cardKey) ? ' checked' : ''} />
        <div class="row-main">
          <div class="row-title">
            <a href="${escapeHtml(getProblemUrl(problem))}" target="_blank" rel="noopener noreferrer">
              ${escapeHtml(getProblemLabel(problem))}. ${escapeHtml(problem.title)}
            </a>
          </div>
          <div class="row-meta">${escapeHtml(platformLabel)}${problem.language ? ` · ${escapeHtml(problem.language)}` : ''}</div>
        </div>
        <div class="row-side">
          ${buildTierBadgeHtml(badgeClass, escapeHtml(problem.tier_name || ''))}
          ${buildImportActionButtonsHtml(problem, cardKey)}
          <span class="row-dim">${escapeHtml(dateText)}</span>
        </div>
      </div>
      <div id="code-view-${escapeHtml(cardKey)}" class="hidden"></div>`;
}

function renderImportCards(container, problems) {
  if (!problems.length) {
    container.innerHTML = hasImportFilter()
      ? '<div class="hint pad-y">검색 결과가 없습니다.</div>'
      : '<div class="alert alert-info">가져온 기록이 없습니다.</div>';
    syncBulkReviewControls();
    return;
  }

  container.innerHTML = problems.map(buildImportCardHtml).join('');

  container.querySelectorAll('.btn-view-code').forEach(button => {
    button.addEventListener('click', () => toggleCodeView(button));
  });
  container.querySelectorAll('.btn-review-imported').forEach(button => {
    button.addEventListener('click', () => requestImportedReview(button));
  });
  container.querySelectorAll('.import-select').forEach(checkbox => {
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) selectedImportKeys.add(checkbox.dataset.key);
      else selectedImportKeys.delete(checkbox.dataset.key);
      syncBulkReviewControls();
    });
  });
  syncBulkReviewControls();
}

/** 고른 개수에 맞춰 버튼 글자와 체크박스를 맞춘다. 다 골랐으면 고르지 않은 칸을 잠근다. */
function syncBulkReviewControls() {
  const count = selectedImportKeys.size;
  const button = document.getElementById('import-bulk-btn');
  button.textContent = `고른 문제 AI 리뷰 (${count}/${BULK_REVIEW_LIMIT})`;
  button.disabled = isBulkReviewing || count === 0;
  document.querySelectorAll('.import-select').forEach(checkbox => {
    const isFull = count >= BULK_REVIEW_LIMIT && !checkbox.checked;
    checkbox.disabled =
      isBulkReviewing || isFull || 'noCode' in checkbox.dataset;
  });
}

/** 고른 문제를 하나씩 리뷰한다. 실패한 문제는 고른 채로 남겨 다시 할 수 있게 한다. */
async function reviewSelectedProblems() {
  const keys = [...selectedImportKeys];
  const failures = [];
  const showMessage = text => {
    // 탭을 다시 열면 목록 껍데기가 새로 그려진다.
    document.getElementById('import-bulk-msg').textContent = text;
  };
  isBulkReviewing = true;
  for (const [i, key] of keys.entries()) {
    showMessage(`${i + 1}/${keys.length} 리뷰 중... (한 문제에 10~20초)`);
    syncBulkReviewControls();
    try {
      await reviewImportedProblem(...splitImportKey(key));
      selectedImportKeys.delete(key);
    } catch (e) {
      failures.push(`${splitImportKey(key)[1]}: ${e.message}`);
    }
    await refreshImportList();
  }
  isBulkReviewing = false;
  syncBulkReviewControls();
  const successCount = keys.length - failures.length;
  showMessage(
    [`${successCount}개 리뷰를 마쳤습니다.`, ...failures].join(' · ')
  );
}

/** `platform-ref` → [platform, ref]. ref(LeetCode slug)에도 하이픈이 있어 첫 하이픈에서만 가른다. */
function splitImportKey(key) {
  const separatorIndex = key.indexOf('-');
  return [key.slice(0, separatorIndex), key.slice(separatorIndex + 1)];
}

async function toggleCodeView(button) {
  const platform = button.dataset.platform;
  const problemReference = button.dataset.problemRef;
  const box = document.getElementById(`code-view-${button.dataset.boxKey}`);
  if (!box.classList.contains('hidden')) {
    box.classList.add('hidden');
    button.textContent = '코드 보기';
    return;
  }
  button.textContent = '닫기';
  if (box.dataset.loaded) {
    box.classList.remove('hidden');
    return;
  }

  box.innerHTML =
    '<div class="hint pad-y"><span class="spinner"></span> 불러오는 중...</div>';
  box.classList.remove('hidden');

  try {
    const data = await fetchJsonOk(
      `/api/solved-history/${encodeURIComponent(platform)}/${encodeURIComponent(problemReference)}`,
      undefined,
      '코드 불러오기 실패'
    );
    const code = data.code || '';
    // loaded 는 성공했을 때만 세운다 — 실패에도 세우면 오류 상태가 영구 캐시돼
    // 다시 눌러도 재시도되지 않는다.
    box.dataset.loaded = '1';
    box.innerHTML = code
      ? `<pre class="code-block code-inline-view">${escapeHtml(code)}</pre>`
      : `<div class="hint pad-y">저장된 코드가 없습니다.</div>`;
  } catch (e) {
    box.innerHTML = `<div class="hint hint-bad pad-y">${escapeHtml(e.message)}</div>`;
  }
}

/** 가져온 기록 하나를 리뷰한다. 이미 리뷰 중이면 오류로 알린다. */
async function reviewImportedProblem(platform, problemReference) {
  const key = `${platform}-${problemReference}`;
  if (reviewingKeys.has(key)) throw new Error('이미 리뷰 중입니다.');
  reviewingKeys.add(key);
  try {
    await fetchJsonOk(
      buildProblemUrl('/api/review-imported', platform, problemReference),
      {method: 'POST'},
      'AI 리뷰 실패'
    );
  } finally {
    reviewingKeys.delete(key);
  }
}

// 목록 데이터를 클로저에 잡지 않는다 — 서버가 정본이라 완료 후 그 페이지를 다시 받으면
// 개수·페이지가 함께 맞는다. 클로저를 잡으면 늦게 끝난 호출이 옛 스냅샷을 되살린다.
async function requestImportedReview(button) {
  const {platform, problemRef} = button.dataset;
  button.disabled = true;
  button.innerHTML = '<span class="spinner"></span>';
  let errorMessage = '';
  try {
    await reviewImportedProblem(platform, problemRef);
    selectedImportKeys.delete(`${platform}-${problemRef}`);
  } catch (e) {
    errorMessage = e.message;
  }
  await refreshImportList();
  if (errorMessage) alert('오류: ' + errorMessage);
}
