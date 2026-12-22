const historyButton = document.getElementById('history-btn');
historyButton.dataset.label = '기록 불러오기';
historyButton.dataset.loadingLabel = '불러오는 중...';
historyButton.addEventListener('click', loadHistory);

// 세대 토큰 — 호출처가 넷이고(버튼 · activateTab · 재리뷰 성공 후 · 필터 입력)
// 그중 탭 전환은 버튼 상태와 무관하다.
let historyToken = 0;
// 현재 페이지·전체 개수. 목록은 서버가 걸러 주므로 클라이언트가 들고 있지 않는다.
let historyPage = 1;
let historyTotalCount = 0;
const HISTORY_PER_PAGE = APPLICATION_METADATA.page_sizes.default;
// 통계의 태그 막대에서 넘어온 태그 조건과 즐겨찾기 조건. 선택칸이 아니라 버튼으로 바꾼다.
let historyTag = '';
let isFavoritesOnly = false;

function buildHistoryQuery() {
  const tierKey = document.getElementById('h-tier').value;
  return buildListQuery({
    query: document.getElementById('h-search').value,
    platform: document.getElementById('h-platform').value,
    efficiency: document.getElementById('h-eff').value,
    tag: historyTag,
    favorites_only: isFavoritesOnly || '',
    sort: document.getElementById('h-sort').value,
    page: historyPage,
    per_page: HISTORY_PER_PAGE,
    // 난이도 그룹은 백준 전용이라 고르면 플랫폼도 백준으로 덮는다.
    ...getTierGroupParameters(tierKey),
  });
}

/** 검색 조건을 정해 리뷰 기록 탭을 연다. 주지 않은 조건은 기본값으로 되돌린다. */
function openHistoryTab({
  efficiency = '',
  sort = APPLICATION_METADATA.review_sorts[0].value,
  platform = '',
  tag = '',
} = {}) {
  ensureHistoryControls();
  document.getElementById('h-search').value = '';
  document.getElementById('h-platform').value = platform;
  document.getElementById('h-tier').value = '';
  document.getElementById('h-eff').value = efficiency;
  document.getElementById('h-sort').value = sort;
  setHistoryTag(tag);
  setFavoritesOnly(false);
  activateTab('history');
}

function setHistoryTag(tag) {
  historyTag = tag;
  const chip = document.getElementById('h-tag');
  chip.textContent = `태그: ${tag} ✕`;
  chip.classList.toggle('hidden', !tag);
}

function setFavoritesOnly(isOn) {
  isFavoritesOnly = isOn;
  const button = document.getElementById('h-favorites');
  button.classList.toggle('active', isOn);
  button.setAttribute('aria-pressed', String(isOn));
}

async function loadHistory({keepPage = false} = {}) {
  ensureHistoryControls();
  const token = ++historyToken;
  setLoading(historyButton, true);
  if (!keepPage) {
    historyPage = 1;
    document.getElementById('h-rows').innerHTML =
      '<div class="alert alert-info"><span class="spinner"></span> 불러오는 중...</div>';
  }

  try {
    const data = await fetchJsonOk(
      `/api/reviews/grouped?${buildHistoryQuery()}`,
      undefined,
      '기록 로딩 실패'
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
    renderProblemList(
      document.getElementById('h-rows'),
      data.problems || [],
      historyTotalCount > 0 || hasHistoryFilter()
    );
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
    showError(document.getElementById('h-rows'), e.message);
  } finally {
    if (token === historyToken) setLoading(historyButton, false);
  }
}

/** 필터가 하나라도 걸려 있는지 — "기록 없음" 과 "검색 결과 없음" 을 가른다. */
function hasHistoryFilter() {
  return (
    Boolean(historyTag) ||
    isFavoritesOnly ||
    ['h-search', 'h-platform', 'h-tier', 'h-eff'].some(
      id => document.getElementById(id).value
    )
  );
}

/** 검색 줄과 목록 자리를 한 번만 만든다. 다시 만들면 다른 탭에 다녀올 때 고른 조건이 풀린다. */
function ensureHistoryControls() {
  if (document.getElementById('history-controls')) return;
  const container = document.getElementById('history-list');
  const controls = document.createElement('div');
  controls.id = 'history-controls';
  controls.className = 'toolbar';
  controls.innerHTML = `
    <input id="h-search" class="input filter-grow" type="text" aria-label="리뷰 기록 검색"
           placeholder="제목 또는 태그 검색..." />
    <select id="h-platform" class="select filter-fixed" data-options="platform-filter" aria-label="플랫폼 필터"></select>
    <select id="h-tier" class="select filter-fixed" data-options="tier-filter" aria-label="난이도 필터"></select>
    <select id="h-eff" class="select filter-fixed" data-options="eff-filter" aria-label="효율 필터"></select>
    <select id="h-sort" class="select filter-fixed" data-options="review-sorts" aria-label="정렬"></select>
    <button type="button" id="h-favorites" class="theme-chip" aria-pressed="false">즐겨찾기만</button>
    <button type="button" id="h-tag" class="theme-chip active hidden" title="태그 조건 지우기"></button>`;
  fillDataOptions(controls);
  container.appendChild(controls);
  const pager = document.createElement('div');
  pager.id = 'h-pager';
  pager.className = 'pager';
  container.appendChild(pager);
  const rows = document.createElement('div');
  rows.id = 'h-rows';
  container.appendChild(rows);
  bindHistoryControls();
}

function bindHistoryControls() {
  // 필터가 바뀌면 첫 페이지부터 다시 받는다. 입력마다 서버를 치지 않도록 묶는다.
  const reloadFirstPage = debounce(() => {
    historyPage = 1;
    loadHistory({keepPage: true});
  });
  ['h-search', 'h-platform', 'h-tier', 'h-eff', 'h-sort'].forEach(id => {
    document.getElementById(id).addEventListener('input', reloadFirstPage);
  });
  document.getElementById('h-favorites').addEventListener('click', () => {
    setFavoritesOnly(!isFavoritesOnly);
    reloadFirstPage();
  });
  document.getElementById('h-tag').addEventListener('click', () => {
    setHistoryTag('');
    // 칩이 사라지며 포커스가 <body> 로 떨어진다 — 검색칸으로 옮긴다.
    document.getElementById('h-search').focus();
    reloadFirstPage();
  });
  // 난이도 그룹은 백준 전용이다 — 다른 플랫폼을 고르면 풀고, 그룹을 고르면 플랫폼을 백준으로 맞춘다.
  document.getElementById('h-platform').addEventListener('change', event => {
    if (event.target.value !== 'boj')
      document.getElementById('h-tier').value = '';
  });
  document.getElementById('h-tier').addEventListener('change', event => {
    if (event.target.value) document.getElementById('h-platform').value = 'boj';
  });
}

function createHistoryRow(problem) {
  const badgeClass = getDifficultyClass(problem.platform, problem.tier);
  const lastEfficiency = problem.last_efficiency;
  const row = document.createElement('div');
  row.className = 'row';
  row.dataset.platform = problem.platform || 'boj';
  row.dataset.problemRef =
    problem.problem_reference || String(problem.problem_id || '');
  row.innerHTML = `
      <div class="row-main">
        <div class="row-title">
          ${problem.is_favorite ? '<span role="img" aria-label="즐겨찾기">★</span>' : ''}
          <a href="${escapeHtml(getProblemUrl(problem))}" target="_blank" rel="noopener noreferrer">
            ${escapeHtml(getProblemLabel(problem))}. ${escapeHtml(problem.title)}
          </a>
        </div>
        <div class="row-meta">${escapeHtml((problem.tags || []).slice(0, 3).join(' · '))}</div>
        ${problem.note ? `<div class="row-meta row-note">메모: ${escapeHtml(problem.note)}</div>` : ''}
      </div>
      <div class="row-side">
        ${buildTierBadgeHtml(badgeClass, escapeHtml(problem.tier_name || ''))}
        <span class="${getEfficiencyClass(lastEfficiency)}">${escapeHtml(getEfficiencyLabel(lastEfficiency))}</span>
        <span class="row-dim">제출 ${escapeHtml(String(problem.submission_count || 0))}회 · ${escapeHtml(formatLocalDate(problem.last_submitted))}</span>
      </div>`;
  makeRowActivatable(row, () =>
    openReviewModal(row.dataset.platform, row.dataset.problemRef)
  );
  return row;
}

function renderProblemList(container, problems, hasAnyRecord = true) {
  container
    .querySelectorAll('.row, .alert')
    .forEach(element => element.remove());

  if (!problems || problems.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'alert alert-info';
    // 기록 없음과 검색 결과 없음을 구분한다.
    empty.textContent = hasAnyRecord
      ? '검색 결과가 없습니다. 검색어나 필터를 확인해주세요.'
      : '아직 리뷰 기록이 없습니다.';
    container.appendChild(empty);
    return;
  }

  const fragment = document.createDocumentFragment();
  problems.forEach(problem => fragment.appendChild(createHistoryRow(problem)));
  container.appendChild(fragment);
}

// 요청 세대 토큰 — 목록의 행을 연달아 누르면 먼저 누른 문제의 늦은 응답이
// 나중에 연 모달의 내용을 덮는다(problem-modal.js 와 같은 규약).
let reviewModalToken = 0;

// 제출 원장 — 회차·날짜·복잡도·판정을 모노로 정렬한다.
function buildLedgerHtml(reviews) {
  return reviews
    .map(
      (review, i) => `
      <button class="ledger-row ${i === 0 ? 'active' : ''}" ${i === 0 ? 'aria-current="true"' : ''} data-idx="${i}">
        <span class="ledger-seq">#${reviews.length - i}</span>
        <span>${escapeHtml(formatLocalDate(review.created_at))}</span>
        <span class="ledger-meta">${escapeHtml(review.complexity || '-')}</span>
        <span class="${getEfficiencyClass(review.efficiency)}">${escapeHtml(getEfficiencyLabel(review.efficiency))}</span>
      </button>`
    )
    .join('');
}

function buildReviewModalHtml(reviews, mark) {
  const first = reviews[0];
  const badgeClass = getDifficultyClass(first.platform, first.tier);
  const tagsHtml = (first.tags || [])
    .map(tag => `<span class="tag">${escapeHtml(tag)}</span>`)
    .join('');
  return `
      <div class="problem-header">
        <span class="problem-title">
          <a href="${escapeHtml(getProblemUrl(first))}" target="_blank" rel="noopener noreferrer">
            ${escapeHtml(getProblemLabel(first))}. ${escapeHtml(first.title)}
          </a>
        </span>
        ${buildTierBadgeHtml(badgeClass, escapeHtml(first.tier_name || ''))}
        ${buildFavoriteButtonHtml(mark.is_favorite)}
        <span class="hint push-right">총 ${reviews.length}회 제출</span>
      </div>
      <div class="tag-list">${tagsHtml || '<span class="tag">태그 없음</span>'}</div>
      ${buildNoteHtml(mark.note)}
      <div class="ledger">${buildLedgerHtml(reviews)}</div>
      <div id="language-solutions-area"></div>
      <div id="submission-detail-area" tabindex="-1"></div>`;
}

function bindLedgerRows(content, reviews) {
  content.querySelectorAll('.ledger-row').forEach(ledgerButton => {
    ledgerButton.addEventListener('click', () => {
      content.querySelectorAll('.ledger-row').forEach(rowButton => {
        rowButton.classList.remove('active');
        rowButton.removeAttribute('aria-current');
      });
      ledgerButton.classList.add('active');
      ledgerButton.setAttribute('aria-current', 'true');
      renderReviewDetail(reviews, Number(ledgerButton.dataset.idx));
      // 포커스는 누른 회차 버튼에 머문다 — 바뀐 상세로 옮겨야 결과 위치가 전달된다.
      document.getElementById('submission-detail-area').focus();
    });
  });
}

async function openReviewModal(platform, problemReference) {
  const modal = document.getElementById('review-modal');
  const content = document.getElementById('modal-content');
  const token = ++reviewModalToken;
  const noteSaved = flushProblemNote();
  modal.classList.remove('hidden');
  content.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 불러오는 중...</div>';
  recoverModalFocus(modal);

  try {
    await noteSaved;
    const data = await fetchJsonOk(
      `/api/reviews/problem/${encodeURIComponent(platform)}/${encodeURIComponent(problemReference)}`,
      undefined,
      '실패'
    );
    if (token !== reviewModalToken) return;
    const reviews = data.reviews;
    if (!reviews.length) throw new Error('기록이 없습니다.');
    content.innerHTML = buildReviewModalHtml(reviews, data.mark);
    bindProblemMark(platform, problemReference, data.mark);
    bindLedgerRows(content, reviews);
    renderReviewDetail(reviews, 0);
    // 언어별 풀이는 따로 조회한다 — 늦거나 실패해도 리뷰 기록은 먼저 보인다.
    renderLanguageSolutionsBox(
      document.getElementById('language-solutions-area'),
      reviews[0],
      () => token === reviewModalToken
    );
  } catch (e) {
    if (token !== reviewModalToken) return;
    content.innerHTML = `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
  }
}

function buildReviewDetailSummaryHtml(review) {
  return `
        <div class="summary-grid">
          <div class="summary-item">
            <div class="summary-label">효율성</div>
            <div class="summary-value ${getEfficiencyClass(review.efficiency)}">${escapeHtml(getEfficiencyLabel(review.efficiency))}</div>
          </div>
          ${review.complexity ? `<div class="summary-item"><div class="summary-label">시간복잡도</div><div class="summary-value">${escapeHtml(review.complexity)}</div></div>` : ''}
          ${
            review.space_complexity
              ? `<div class="summary-item"><div class="summary-label">공간복잡도</div>
            <div class="summary-value">${escapeHtml(review.space_complexity)}</div></div>`
              : ''
          }
          ${
            review.solve_seconds
              ? `<div class="summary-item"><div class="summary-label">풀이 시간</div>
            <div class="summary-value">${formatDuration(review.solve_seconds)}</div></div>`
              : ''
          }
          ${review.better_algorithm ? `<div class="summary-item"><div class="summary-label">더 나은 알고리즘</div><div class="summary-value summary-value-sm">${escapeHtml(review.better_algorithm)}</div></div>` : ''}
        </div>`;
}

function buildReviewPointsHtml(review) {
  const strengthsHtml = (review.strengths || [])
    .map(strength => `<li>${escapeHtml(strength)}</li>`)
    .join('');
  const weaknessesHtml = (review.weaknesses || [])
    .map(weakness => `<li>${escapeHtml(weakness)}</li>`)
    .join('');
  if (!strengthsHtml && !weaknessesHtml) return '';
  return `
        <div class="points-grid">
          <div class="points-box good"><h4>잘한 점</h4><ul>${strengthsHtml || '<li>-</li>'}</ul></div>
          <div class="points-box bad"><h4>개선할 점</h4><ul>${weaknessesHtml || '<li>-</li>'}</ul></div>
        </div>`;
}

function buildReviewDetailHtml(review, isPending, actionHtml, hasPrevious) {
  return `${buildReviewDetailSummaryHtml(review)}
        ${actionHtml}
        ${buildReviewPointsHtml(review)}
        ${
          isPending
            ? ''
            : `
        <div class="feedback-box">
          <h4>피드백</h4>
          <div class="markdown-body">${renderMarkdown(review.feedback)}</div>
        </div>`
        }
        <div class="code-section">
          <div class="field-head">
            <span class="label">제출 코드</span>
            <button type="button" id="reuse-code-btn" class="btn-ghost">이 코드로 다시 풀기</button>
            ${hasPrevious ? '<button type="button" id="code-diff-btn" class="btn-ghost" aria-pressed="false">이전 회차와 비교</button>' : ''}
          </div>
          <div id="submitted-code">${buildSubmittedCodeHtml(review)}</div>
        </div>`;
}

function buildSubmittedCodeHtml(review) {
  return `<pre class="code-block">${escapeHtml(review.code)}</pre>`;
}

/** 제출 코드 자리를 이전 회차에서 바뀐 줄 표시로 바꾸거나 되돌린다. */
function toggleCodeDiff(button, review, previous) {
  const isComparing = button.getAttribute('aria-pressed') !== 'true';
  button.setAttribute('aria-pressed', String(isComparing));
  button.textContent = isComparing ? '제출 코드만 보기' : '이전 회차와 비교';
  document.getElementById('submitted-code').innerHTML = isComparing
    ? buildCodeDiffHtml(previous.code, review.code)
    : buildSubmittedCodeHtml(review);
}

function renderReviewDetail(reviews, index) {
  const review = reviews[index];
  const isPending = review.efficiency === PENDING_EFFICIENCY;
  // index 0 이 최신 회차 — 서버의 재리뷰/재푸시는 문제의 최신 회차를 대상으로 동작한다.
  const actionHtml = buildRereviewActionHtml(review, isPending, index === 0);
  const previous = reviews[index + 1];
  document.getElementById('submission-detail-area').innerHTML =
    buildReviewDetailHtml(review, isPending, actionHtml, Boolean(previous));

  document
    .getElementById('code-diff-btn')
    ?.addEventListener('click', event =>
      toggleCodeDiff(event.currentTarget, review, previous)
    );
  document
    .getElementById('rereview-btn')
    ?.addEventListener('click', runRereview);
  // 모든 회차에 준다 — 재리뷰는 서버가 최신 회차만 다루지만 불러오기는
  // 순수 클라이언트 동작이라 과거 회차에도 유효하다.
  document.getElementById('reuse-code-btn').addEventListener('click', () => {
    if (!confirmEditorOverwrite()) return;
    closeReviewModal();
    fillReviewForm(review, reviews.length - index, reviews.length);
  });
}

// 재리뷰 / 문서 재업로드 액션 영역. 서버는 문제의 최신 회차를 대상으로 동작하므로
// 버튼도 최신 회차에서만 준다 — 과거 회차에 버튼을 두면 눌러도 아무 일이 없다.
function buildRereviewActionHtml(review, isPending, isLatest) {
  if (!isLatest) {
    return isPending
      ? `<div class="alert alert-info">
           리뷰 대기 회차입니다. 이후 회차에 리뷰가 있어 이 회차는 대기 상태로 남습니다.
         </div>`
      : '';
  }

  const label = isPending ? '지금 AI 리뷰 실행' : 'GitHub 문서 다시 올리기';
  const notice = isPending
    ? `<div class="alert alert-info">
         AI 리뷰 대기 중입니다. LLM을 쓸 수 있을 때 아래 버튼을 누르면 리뷰 기록과 GitHub README가 함께 갱신됩니다.
       </div>`
    : '';
  return `${notice}
    <div class="action-row">
      <button id="rereview-btn" class="btn-primary btn-sm"
        data-platform="${escapeHtml(review.platform)}" data-problem-ref="${escapeHtml(review.problem_reference)}"
        data-label="${escapeHtml(label)}" data-loading-label="처리 중... (리뷰는 10~20초)">
        ${label}
      </button>
      <span id="rereview-msg" class="action-msg"></span>
    </div>`;
}

async function runRereview(event) {
  const button = event.currentTarget;
  const messageElement = document.getElementById('rereview-msg');
  const platform = button.dataset.platform;
  const problemReference = button.dataset.problemRef;
  const modalToken = reviewModalToken; // 이 재리뷰를 시작한 모달의 세대
  setLoading(button, true);
  messageElement.textContent = '';
  messageElement.className = 'action-msg';

  try {
    const data = await fetchJsonOk(
      `/api/rereview/${encodeURIComponent(platform)}/${encodeURIComponent(problemReference)}`,
      {method: 'POST'},
      '재리뷰 실패'
    );
    if (!data.pushed) {
      alert(
        `${data.detail || 'GitHub 갱신에 실패했습니다.'}\n\n` +
          "최신 회차의 'GitHub 문서 다시 올리기' 버튼으로 업로드만 재시도할 수 있습니다 (리뷰는 다시 돌리지 않습니다)."
      );
    }
    // 이 재리뷰를 시작한 모달이 그대로일 때만 재렌더한다 — 재리뷰는 10~20초라 그 사이
    // 사용자가 닫거나 다른 문제를 열 수 있다.
    if (
      modalToken === reviewModalToken &&
      !document.getElementById('review-modal').classList.contains('hidden')
    ) {
      await openReviewModal(platform, problemReference);
    }
    loadHistory();
    refreshHome();
  } catch (e) {
    setLoading(button, false);
    messageElement.textContent = e.message;
    messageElement.classList.add('bad');
  }
}

// 닫기 경로를 한 곳으로 모은다 — 세대 토큰 무효화와 .hidden 부여가 항상 함께 일어나야
// 진행 중인 조회의 늦은 응답이 닫힌 모달에 렌더되지 않는다.
function closeReviewModal() {
  flushProblemNote();
  reviewModalToken++;
  document.getElementById('review-modal').classList.add('hidden');
}

document
  .getElementById('modal-close')
  .addEventListener('click', closeReviewModal);
// Esc·포커스 트랩·초기 포커스는 공통 모듈이 담당한다.
registerModal('review-modal', closeReviewModal, {
  initialFocus: '#modal-close',
});
document.getElementById('review-modal').addEventListener('click', event => {
  if (event.target === event.currentTarget) closeReviewModal();
});
