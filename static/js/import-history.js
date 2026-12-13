// 요청 세대 토큰 — 탭 전환과 가져오기 3종 완료에서 불려 겹쳐 실행된다.
let _importToken = 0;

// 진행 중인 AI 리뷰의 `platform-ref` 집합. 진행 중 상태를 버튼 노드에만 두면 검색·정렬·
// 페이지 이동이 목록을 innerHTML 로 교체할 때 사라져, 같은 문제에 유료 호출이 두 번 나간다.
const _reviewingKeys = new Set();

// 목록은 서버가 걸러 준다 — 전 행을 받아 클라이언트에서 거르면 응답이 기록 수에 비례해
// 자라고, 그 스냅샷을 잡은 클로저가 늦게 끝나 화면을 되돌린다.
let _importPage = 1;
let _importTotalCount = 0;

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
    page: _importPage,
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
  _importPage = 1;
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
      <div id="import-cards"></div>
      <div id="import-pager" class="pager"></div>
    </div>`;
  fillDataOptions(list);

  // 필터가 바뀌면 첫 페이지부터 다시 받는다. 입력마다 서버를 치지 않도록 묶는다.
  const reloadFirstPage = debounce(() => {
    _importPage = 1;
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
    _importPage = 1;
    refreshImportList();
  });
}

async function refreshImportList() {
  const token = ++_importToken;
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
    if (token !== _importToken) return;
    container.innerHTML = `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
    return;
  }
  if (token !== _importToken) return;

  _importTotalCount = data.total || 0;
  document.getElementById('import-count').textContent = _importTotalCount;
  renderImportCards(container, data.problems || []);
  renderPager(
    document.getElementById('import-pager'),
    _importPage,
    Math.max(1, Math.ceil(_importTotalCount / getImportPageSize())),
    page => {
      _importPage = page;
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
         <button class="btn-sm btn-ai btn-review-imported" data-platform="${platform}" data-problem-ref="${problemReference}"${_reviewingKeys.has(cardKey) ? ' disabled' : ''}>AI 리뷰</button>`;
}

function buildImportCardHtml(problem) {
  const badgeClass = getDifficultyClass(problem.platform, problem.tier);
  const cardKey = `${problem.platform || 'boj'}-${problem.problem_reference || problem.problem_id}`;
  const platformLabel = getPlatformSpecification(problem.platform).label;
  return `
      <div class="row row-static">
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
          <span class="row-dim">${escapeHtml(formatLocalDate(problem.imported_at))}</span>
        </div>
      </div>
      <div id="code-view-${escapeHtml(cardKey)}" class="hidden"></div>`;
}

function renderImportCards(container, problems) {
  if (!problems.length) {
    container.innerHTML = hasImportFilter()
      ? '<div class="hint pad-y">검색 결과가 없습니다.</div>'
      : '<div class="alert alert-info">가져온 기록이 없습니다.</div>';
    return;
  }

  container.innerHTML = problems.map(buildImportCardHtml).join('');

  container.querySelectorAll('.btn-view-code').forEach(button => {
    button.addEventListener('click', () => toggleCodeView(button));
  });
  container.querySelectorAll('.btn-review-imported').forEach(button => {
    button.addEventListener('click', () => requestImportedReview(button));
  });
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

// 목록 데이터를 클로저에 잡지 않는다 — 서버가 정본이라 완료 후 그 페이지를 다시 받으면
// 개수·페이지가 함께 맞는다. 클로저를 잡으면 늦게 끝난 호출이 옛 스냅샷을 되살린다.
async function requestImportedReview(button) {
  const platform = button.dataset.platform;
  const problemReference = button.dataset.problemRef;
  const key = `${platform}-${problemReference}`;
  if (_reviewingKeys.has(key)) return;
  _reviewingKeys.add(key);
  button.disabled = true;
  button.innerHTML = '<span class="spinner"></span>';

  try {
    await fetchJsonOk(
      `/api/review-imported/${encodeURIComponent(platform)}/${encodeURIComponent(problemReference)}`,
      {method: 'POST'},
      'AI 리뷰 실패'
    );
  } catch (e) {
    _reviewingKeys.delete(key);
    await refreshImportList();
    alert('오류: ' + e.message);
    return;
  }
  _reviewingKeys.delete(key);
  await refreshImportList();
}
