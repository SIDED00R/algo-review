// 홈 탭 — 현황 요약과 제출 달력, 이어서 풀 임시 저장본, 나중에 풀 문제, 복습할 문제, 다시 풀어볼 문제, 최근 리뷰.
// 칸마다 따로 조회한다. 한 칸이 늦거나 실패해도 나머지는 보인다.
const HOME_LIST_SIZE = 5;
// '모두 보기'로 펼친 목록의 id. 행 하나를 지워 목록을 다시 그려도 펼친 채로 둔다.
const expandedHomeLists = new Set();
// 다시 풀어볼 문제로 고르는 최신 판정과 정렬(APPLICATION_METADATA 의 efficiencies·review_sorts 키).
const RETRY_FILTERS = {efficiency: 'poor', sort: 'oldest'};
// 달력 칸 색 단계가 시작하는 하루 제출 수. 단계 색은 tokens.css 의 --activity-1~4 다.
const ACTIVITY_LEVEL_STARTS = [1, 2, 3, 5];
const WEEKDAY_NAMES = ['일', '월', '화', '수', '목', '금', '토'];

// 세대 토큰 — 탭 전환과 뷰어 닫기가 겹치면 먼저 보낸 조회의 늦은 응답이 새 목록을 덮는다.
let homeToken = 0;

function loadHome() {
  const token = ++homeToken;
  loadHomeSection('home-overview', '/api/overview', renderOverview, token);
  loadHomeSection('home-drafts', '/api/drafts', renderHomeDrafts, token);
  loadHomeSection(
    'home-saved',
    '/api/saved-problems',
    renderSavedProblems,
    token
  );
  loadHomeSection(
    'home-repeats',
    `/api/repeats?utc_offset_minutes=${-new Date().getTimezoneOffset()}`,
    renderRepeats,
    token
  );
  loadHomeSection(
    'home-retry',
    `/api/reviews/grouped?${buildListQuery({...RETRY_FILTERS, per_page: HOME_LIST_SIZE})}`,
    renderRetryProblems,
    token
  );
  loadHomeSection(
    'home-recent',
    `/api/reviews/grouped?${buildListQuery({per_page: HOME_LIST_SIZE})}`,
    renderRecentReviews,
    token
  );
}

/** 홈이 보이는 중이면 다시 불러온다. 홈 위에 뜬 창에서 기록이나 임시 저장본이 바뀐 뒤에 부른다. */
function refreshHome() {
  if (document.getElementById('tab-home').classList.contains('active'))
    loadHome();
}

async function loadHomeSection(containerId, url, render, token) {
  const container = document.getElementById(containerId);
  try {
    const data = await fetchJsonOk(url, undefined, '불러오지 못했습니다.');
    if (token !== homeToken) return;
    // 내용을 갈아 끼우면 포커스가 <body> 로 떨어진다 — 같은 행이 남아 있으면 되돌린다.
    const focusedKey = container.contains(document.activeElement)
      ? document.activeElement.dataset.key
      : undefined;
    render(container, data);
    if (focusedKey)
      container
        .querySelector(`[data-key="${CSS.escape(focusedKey)}"]`)
        ?.focus();
  } catch (e) {
    if (token !== homeToken) return;
    showError(container, e.message);
  }
}

// ── 현황 ──

/** 날짜(YYYY-MM-DD, 보는 사람의 시간대) → 제출 수. */
function countSubmissionsByDate(submissionTimes) {
  const countByDate = new Map();
  submissionTimes.forEach(time => {
    const date = formatLocalDate(time);
    countByDate.set(date, (countByDate.get(date) || 0) + 1);
  });
  return countByDate;
}

/** 오늘에서 dayOffset 일 떨어진 날. 하루를 24시간으로 더하면 일광 절약 시간제에서 날짜가 밀린다. */
function getDayFromToday(dayOffset) {
  const today = new Date();
  return new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate() + dayOffset
  );
}

function getDateKey(day) {
  return formatLocalDate(day.toISOString());
}

/** 제출이 이어진 날 수. 오늘 아직 제출하지 않았으면 어제까지 센다. */
function countStreakDays(countByDate) {
  let dayOffset = countByDate.has(getDateKey(getDayFromToday(0))) ? 0 : -1;
  let streakDays = 0;
  while (countByDate.has(getDateKey(getDayFromToday(dayOffset)))) {
    streakDays++;
    dayOffset--;
  }
  return streakDays;
}

/** 그 주 일요일이 오늘에서 떨어진 날 수. weekOffset 은 이번 주가 0, 지난주가 -1 이다. */
function getWeekStartOffset(weekOffset) {
  return weekOffset * 7 - new Date().getDay();
}

function countWeekSubmissions(countByDate, weekOffset) {
  const firstDayOffset = getWeekStartOffset(weekOffset);
  return WEEKDAY_NAMES.reduce((total, _, i) => {
    const date = getDateKey(getDayFromToday(firstDayOffset + i));
    return total + (countByDate.get(date) || 0);
  }, 0);
}

function buildSummaryItemHtml(label, value, note) {
  return `
    <div class="summary-item">
      <div class="summary-label">${escapeHtml(label)}</div>
      <div class="summary-value">${escapeHtml(value)}</div>
      <div class="summary-note">${escapeHtml(note)}</div>
    </div>`;
}

function buildPendingItemHtml(pendingCount) {
  const label = findEfficiency(PENDING_EFFICIENCY).label;
  if (!pendingCount)
    return buildSummaryItemHtml(label, '0문제', '밀린 리뷰 없음');
  return `
    <button type="button" id="home-pending" class="summary-item summary-button">
      <span class="summary-label">${escapeHtml(label)}</span>
      <span class="summary-value">${escapeHtml(String(pendingCount))}문제</span>
      <span class="summary-note">기록에서 보기</span>
    </button>`;
}

function buildPlatformItemHtml(overview) {
  const specification = getPlatformSpecification(overview.platform);
  return buildSummaryItemHtml(
    specification.label,
    `${overview.total_reviews}문제`,
    overview.average_tier
      ? `${specification.averageLabel} ${overview.average_tier_name}`
      : '난이도 기록 없음'
  );
}

function renderOverview(container, data) {
  const countByDate = countSubmissionsByDate(data.submission_times);
  const hasSubmittedToday = countByDate.has(getDateKey(getDayFromToday(0)));
  container.innerHTML = `
    <div class="home-summary">
      ${buildSummaryItemHtml(
        '이번 주 제출',
        `${countWeekSubmissions(countByDate, 0)}회`,
        `지난주 ${countWeekSubmissions(countByDate, -1)}회`
      )}
      ${buildSummaryItemHtml(
        '연속 제출',
        `${countStreakDays(countByDate)}일`,
        hasSubmittedToday ? '오늘 제출함' : '오늘은 아직 없음'
      )}
      ${buildPendingItemHtml(data.pending_count)}
      ${data.platforms.map(buildPlatformItemHtml).join('')}
    </div>
    ${buildActivityHtml(countByDate, data.activity_weeks)}`;
  document
    .getElementById('home-pending')
    ?.addEventListener('click', () =>
      openHistoryTab({efficiency: PENDING_EFFICIENCY})
    );
  bindActivityCaption(container);
}

// ── 제출 달력 ── 한 열이 일요일에 시작하는 한 주고, 마지막 열이 이번 주다.

function getActivityLevel(count) {
  return ACTIVITY_LEVEL_STARTS.filter(start => count >= start).length;
}

function buildActivityWeekHtml(countByDate, weekOffset) {
  const firstDayOffset = getWeekStartOffset(weekOffset);
  const days = WEEKDAY_NAMES.map((_, i) => getDayFromToday(firstDayOffset + i));
  // 1일이 든 주 위에 달 이름을 쓴다. 이번 주는 글자가 달력 오른쪽으로 넘쳐 뺀다.
  const monthStart = days.find(day => day.getDate() === 1);
  const monthLabel =
    monthStart && weekOffset < 0 ? `${monthStart.getMonth() + 1}월` : '';
  const cells = days.map((day, i) => {
    if (firstDayOffset + i > 0) return '<span></span>';
    const date = getDateKey(day);
    const count = countByDate.get(date) || 0;
    return `<span class="activity-cell activity-${getActivityLevel(count)}"
      data-caption="${date} (${WEEKDAY_NAMES[i]}) 제출 ${count}회"></span>`;
  });
  return `<span class="activity-month">${monthLabel}</span>${cells.join('')}`;
}

/** 달력에 그린 날만 센 한 줄 요약. 서버는 달력보다 며칠 앞의 제출까지 준다. */
function buildActivitySummary(countByDate, weekCount) {
  const firstDate = getDateKey(
    getDayFromToday(getWeekStartOffset(1 - weekCount))
  );
  const counts = [...countByDate]
    .filter(([date]) => date >= firstDate)
    .map(([, count]) => count);
  const totalCount = counts.reduce((total, count) => total + count, 0);
  return `최근 1년 동안 ${counts.length}일, ${totalCount}회 제출`;
}

function buildActivityHtml(countByDate, weekCount) {
  const summary = buildActivitySummary(countByDate, weekCount);
  // 글자가 붙지 않게 하루씩 걸러 월·수·금만 쓴다.
  const weekdayLabels = WEEKDAY_NAMES.map(
    (name, i) => `<span class="activity-weekday">${i % 2 ? name : ''}</span>`
  );
  const weeks = Array.from({length: weekCount}, (_, i) =>
    buildActivityWeekHtml(countByDate, i - weekCount + 1)
  );
  const legendCells = [0, ...ACTIVITY_LEVEL_STARTS].map(
    count =>
      `<span class="activity-cell activity-${getActivityLevel(count)}"></span>`
  );
  return `
    <div class="activity-scroll">
      <div class="activity-grid" role="img" aria-label="제출 달력. ${summary}">
        <span></span>${weekdayLabels.join('')}${weeks.join('')}
      </div>
    </div>
    <div class="activity-foot">
      <span class="activity-caption" data-default="${summary}">${summary}</span>
      <span class="activity-legend" aria-hidden="true">적음 ${legendCells.join('')} 많음</span>
    </div>`;
}

/** 달력 칸에 올리면 아래 설명 줄이 그날의 제출 수로 바뀐다. */
function bindActivityCaption(container) {
  const grid = container.querySelector('.activity-grid');
  const caption = container.querySelector('.activity-caption');
  grid.addEventListener('pointerover', event => {
    caption.textContent =
      event.target.dataset.caption || caption.dataset.default;
  });
  grid.addEventListener('pointerleave', () => {
    caption.textContent = caption.dataset.default;
  });
  // 좁은 화면에서는 달력이 가로로 넘친다 — 최근 주가 보이게 오른쪽 끝에서 시작한다.
  const scroller = container.querySelector('.activity-scroll');
  scroller.scrollLeft = scroller.scrollWidth;
}

// ── 문제 목록 ──

/** 홈 목록의 행 하나. sideHtml 은 이스케이프한 HTML 이다. 제목과 난이도를 모르는 임시 저장본은
 *  플랫폼 이름 배지와 문제 번호로 보인다. */
function buildHomeRowHtml({key, platform, tierName, title, label, sideHtml}) {
  const specification = getPlatformSpecification(platform);
  const badgeHtml = buildTierBadgeHtml(
    tierName ? specification.getViewerBadgeClass(tierName) : '',
    escapeHtml(tierName || specification.label)
  );
  const nameHtml = title
    ? `${escapeHtml(title)} <span class="problem-row-id">#${escapeHtml(label)}</span>`
    : escapeHtml(label);
  return `
    <div class="problem-row" data-key="${escapeHtml(key)}">
      ${badgeHtml}
      <span class="problem-row-title">${nameHtml}</span>
      <span class="problem-row-side">${sideHtml}</span>
    </div>`;
}

function buildReviewRowHtml(problem, sideHtml) {
  return buildHomeRowHtml({
    key: `${problem.platform}:${problem.problem_reference}`,
    platform: problem.platform,
    tierName: problem.tier_name,
    title: problem.title,
    label: getProblemLabel(problem),
    sideHtml,
  });
}

/** 행을 그리고 누르면 activate(항목) 을 부르게 한다. 항목이 없으면 안내 문구를 보인다.
 *  HOME_LIST_SIZE 개까지 보이고 나머지는 '모두 보기'를 누르면 펼친다. */
function renderHomeRows(container, items, buildRowHtml, activate, emptyText) {
  if (!items.length) {
    container.innerHTML = `<div class="alert alert-info">${escapeHtml(emptyText)}</div>`;
    return;
  }
  const isCollapsed =
    items.length > HOME_LIST_SIZE && !expandedHomeLists.has(container.id);
  container.innerHTML = `
    <div class="problem-list">${items.map(buildRowHtml).join('')}</div>
    ${isCollapsed ? `<div class="home-more"><button type="button" class="btn-ghost">${items.length}개 모두 보기</button></div>` : ''}`;
  const rows = container.querySelectorAll('.problem-row');
  rows.forEach((row, i) => {
    makeRowActivatable(row, () => activate(items[i]));
    row.classList.toggle('hidden', isCollapsed && i >= HOME_LIST_SIZE);
  });
  container.querySelector('.home-more')?.addEventListener('click', event => {
    expandedHomeLists.add(container.id);
    event.currentTarget.remove();
    rows.forEach(row => row.classList.remove('hidden'));
    rows[HOME_LIST_SIZE].focus();
  });
}

/** 문제 하나를 뷰어로 연다. */
function openHomeProblem(problem) {
  openProblemModal(
    problem.platform,
    problem.problem_reference,
    problem.title,
    problem.tier_name
  );
}

function buildDraftRowHtml(draft) {
  const mode = draft.solution_language ? ' 언어별 풀이' : '';
  const language = `${getRunLanguageLabel(draft.language)}${mode}`;
  return buildHomeRowHtml({
    key: draft.draft_key,
    platform: draft.platform,
    tierName: draft.tier_name,
    title: draft.title,
    label: draft.problem_reference,
    sideHtml: `
      <span>${escapeHtml(language)} · ${escapeHtml(formatLocalMonthDayTime(draft.updated_at))}</span>
      <button type="button" class="btn-ghost" data-delete-draft="${escapeHtml(draft.draft_key)}">지우기</button>`,
  });
}

function openDraft(draft) {
  openProblemModal(
    draft.platform,
    draft.problem_reference,
    draft.title,
    draft.tier_name,
    {solutionLanguage: draft.solution_language}
  );
}

function renderHomeDrafts(container, data) {
  renderHomeRows(
    container,
    data.drafts,
    buildDraftRowHtml,
    openDraft,
    '작성 중인 코드가 없습니다.'
  );
  container.querySelectorAll('[data-delete-draft]').forEach(button => {
    button.addEventListener('click', () => deleteDraft(button));
  });
}

async function deleteDraft(button) {
  if (!confirm('임시 저장한 코드를 지울까요? 되돌릴 수 없습니다.')) return;
  button.disabled = true;
  try {
    // 빈 코드를 저장하면 서버가 저장본을 지운다.
    await fetchJsonOk(
      `/api/drafts/${encodeURIComponent(button.dataset.deleteDraft)}`,
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({code: ''}),
      },
      '임시 저장본을 지우지 못했습니다.'
    );
    refreshHome();
  } catch (e) {
    button.disabled = false;
    alert(e.message);
  }
}

/** 행 버튼 하나를 배선한다 — 서버에 반영하고 홈을 다시 그린다. problems 는 행 순서 그대로다. */
function bindHomeRowButtons(container, problems, request) {
  container.querySelectorAll('[data-row-action]').forEach((button, i) => {
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        await request(problems[i]);
        refreshHome();
      } catch (e) {
        button.disabled = false;
        alert(e.message);
      }
    });
  });
}

function renderSavedProblems(container, data) {
  rememberSavedProblems(data.problems);
  renderHomeRows(
    container,
    data.problems,
    problem =>
      buildReviewRowHtml(
        problem,
        '<button type="button" class="btn-ghost" data-row-action>빼기</button>'
      ),
    openHomeProblem,
    "담아 둔 문제가 없습니다. 추천·테마 목록에서 '나중에 풀기'를 누르면 여기에 모입니다."
  );
  bindHomeRowButtons(container, data.problems, problem =>
    removeSavedProblem(problem.platform, problem.problem_reference)
  );
}

function renderRepeats(container, data) {
  renderHomeRows(
    container,
    data.repeats,
    problem => {
      const overdue = problem.overdue_days
        ? `${problem.overdue_days}일 지남`
        : '오늘';
      return buildReviewRowHtml(
        problem,
        `<span>${escapeHtml(`${problem.interval_days}일 뒤 복습 · ${overdue}`)}</span>
         <button type="button" class="btn-ghost" data-row-action>복습함</button>`
      );
    },
    openHomeProblem,
    '오늘 복습할 문제가 없습니다.'
  );
  bindHomeRowButtons(container, data.repeats, problem =>
    fetchJsonOk(
      buildProblemUrl(
        '/api/repeats',
        problem.platform,
        problem.problem_reference
      ),
      {method: 'POST'},
      '복습을 기록하지 못했습니다.'
    )
  );
}

function renderRetryProblems(container, data) {
  renderHomeRows(
    container,
    data.problems,
    problem =>
      buildReviewRowHtml(
        problem,
        `<span>${escapeHtml(formatLocalDate(problem.last_submitted))}</span>`
      ),
    openHomeProblem,
    `${findEfficiency(RETRY_FILTERS.efficiency).label} 판정을 받은 문제가 없습니다.`
  );
}

function renderRecentReviews(container, data) {
  renderHomeRows(
    container,
    data.problems,
    problem => {
      const efficiency = problem.last_efficiency;
      return buildReviewRowHtml(
        problem,
        `<span class="${getEfficiencyClass(efficiency)}">${escapeHtml(getEfficiencyLabel(efficiency))}</span>
         <span>${escapeHtml(formatLocalDate(problem.last_submitted))}</span>`
      );
    },
    problem => openReviewModal(problem.platform, problem.problem_reference),
    '아직 리뷰 기록이 없습니다.'
  );
}

document
  .getElementById('home-retry-all')
  .addEventListener('click', () => openHistoryTab(RETRY_FILTERS));
document
  .getElementById('home-recent-all')
  .addEventListener('click', () => openHistoryTab());
