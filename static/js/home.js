// 홈 탭 — 오늘 풀 문제, 사이트별 현황, 이어서 풀 임시 저장본, 최근 리뷰, 복습할 문제, 다시 풀어볼 문제, 제출 달력.
// 칸마다 따로 조회한다. 한 칸이 늦거나 실패해도 나머지는 보인다.
const HOME_ROW_COUNT = 5;
// 다시 풀어볼 문제로 고르는 최신 판정과 정렬(APPLICATION_METADATA 의 efficiencies·review_sorts 키).
const RETRY_FILTERS = {efficiency: 'poor', sort: 'oldest'};

const TODAY_ART_HTML = `
  <svg class="today-art" viewBox="0 0 240 140" aria-hidden="true">
    <g class="today-edges">
      <path d="M24 70 90 22M90 22 96 116M90 22 164 54M96 116 214 104" />
      <path class="is-route" d="M24 70 96 116 164 54 214 104" />
    </g>
    <g class="today-nodes">
      <circle cx="24" cy="70" r="15" /><circle class="is-open" cx="90" cy="22" r="15" />
      <circle cx="96" cy="116" r="15" /><circle cx="164" cy="54" r="15" /><circle cx="214" cy="104" r="15" />
    </g>
    <g class="today-names">
      <text x="24" y="70">A</text><text class="is-open" x="90" y="22">B</text>
      <text x="96" y="116">C</text><text x="164" y="54">D</text><text x="214" y="104">E</text>
    </g>
  </svg>`;

// '모두 보기'로 펼친 목록의 id. 행 하나를 지워 목록을 다시 그려도 펼친 채로 둔다.
const expandedHomeLists = new Set();

// 세대 토큰 — 탭 전환과 뷰어 닫기가 겹치면 먼저 보낸 조회의 늦은 응답이 새 목록을 덮는다.
let homeToken = 0;

// 배너에 보이는 문제의 번호. 홈을 다시 불러와도 보던 문제를 그대로 둔다.
let todayReference = '';

function loadHome() {
  const token = ++homeToken;
  loadHomeSection(
    'home-today',
    `/api/recommend?platform=${APPLICATION_METADATA.default_statistics_platform}`,
    renderToday,
    token
  );
  loadHomeSection('home-overview', '/api/overview', renderOverview, token);
  loadHomeSection('home-drafts', '/api/drafts', renderHomeDrafts, token);
  loadHomeSection(
    'home-repeats',
    `/api/repeats?utc_offset_minutes=${-new Date().getTimezoneOffset()}`,
    renderRepeats,
    token
  );
  loadHomeSection(
    'home-retry',
    `/api/reviews/grouped?${buildListQuery({...RETRY_FILTERS, per_page: HOME_ROW_COUNT})}`,
    renderRetryProblems,
    token
  );
  loadHomeSection(
    'home-recent',
    `/api/reviews/grouped?${buildListQuery({per_page: HOME_ROW_COUNT})}`,
    renderRecentReviews,
    token
  );
}

/** 홈이 보이는 중이면 다시 불러온다. 홈 위에 뜬 창에서 기록이나 임시 저장본이 바뀐 뒤에 부른다. */
function refreshHome() {
  if (document.getElementById('tab-home').classList.contains('active')) {
    loadHome();
  }
}

async function loadHomeSection(containerId, url, render, token) {
  const container = document.getElementById(containerId);
  let data;
  try {
    data = await fetchJsonOk(url, undefined, '불러오지 못했습니다.');
  } catch (e) {
    if (token !== homeToken) return;
    showError(container, e.message);
    return;
  }
  if (token !== homeToken) return;
  // 내용을 갈아 끼우면 포커스가 <body> 로 떨어진다 — 같은 행이 남아 있으면 되돌린다.
  const focusedKey = container.contains(document.activeElement)
    ? document.activeElement.dataset.key
    : undefined;
  render(container, data);
  if (focusedKey) {
    container.querySelector(`[data-key="${CSS.escape(focusedKey)}"]`)?.focus();
  }
}

// ── 오늘 풀 문제 ── 추천 결과를 한 문제씩 보인다.

function renderToday(container, data) {
  const choices = (data.recommendations || []).flatMap(recommendation =>
    recommendation.problems.map(problem => ({
      ...problem,
      tag: recommendation.tag,
      reason: recommendation.reason,
    }))
  );
  if (!choices.length) {
    container.innerHTML = buildTodayHtml({
      heading: '오늘 풀 문제를 골라 보세요',
      note: data.error
        ? data.error
        : '풀이 기록이 쌓이면 약한 분야에서 한 문제를 골라 드립니다.',
      actionsHtml:
        '<button type="button" class="btn-primary btn-large" data-today-browse>문제 보기</button>',
    });
    container
      .querySelector('[data-today-browse]')
      .addEventListener('click', () => activateTab('problems'));
    return;
  }
  const shown = Math.max(
    0,
    choices.findIndex(problem => problem.problem_reference === todayReference)
  );
  showTodayProblem(container, choices, shown);
}

function buildTodayHtml({heading, note, actionsHtml}) {
  return `
    <div class="today">
      ${TODAY_ART_HTML}
      <div class="today-text">
        <h2>${escapeHtml(heading)}</h2>
        <p class="description">${escapeHtml(note)}</p>
      </div>
      <div class="today-actions">${actionsHtml}</div>
    </div>`;
}

function showTodayProblem(container, choices, index) {
  const problem = choices[index];
  todayReference = problem.problem_reference;
  rememberRecommendedProblem(problem.platform, problem.problem_reference);
  const level = findProblemLevel(problem.platform, problem);
  const name = [level?.label, getProblemName(problem)]
    .filter(Boolean)
    .join(', ');
  container.innerHTML = buildTodayHtml({
    heading: `오늘은 ${problem.title}${pickObjectParticle(problem.title)} 풀어 보세요`,
    note: `${name}. ${problem.tag}: ${problem.reason}`,
    actionsHtml: `
      ${choices.length > 1 ? '<button type="button" class="btn-secondary" data-today-next>다른 문제</button>' : ''}
      <button type="button" class="btn-primary btn-large" data-today-open>풀기</button>`,
  });
  container
    .querySelector('[data-today-open]')
    .addEventListener('click', () => openHomeProblem(problem));
  container
    .querySelector('[data-today-next]')
    ?.addEventListener('click', () => {
      showTodayProblem(container, choices, (index + 1) % choices.length);
      container.querySelector('[data-today-next]').focus();
    });
}

/** 제목 뒤에 붙는 목적격 조사. 한글이 아닌 글자로 끝나면 읽는 소리를 알 수 없어 둘 다 쓴다. */
function pickObjectParticle(title) {
  const HANGUL_FIRST = 0xac00;
  const HANGUL_LAST = 0xd7a3;
  const FINAL_CONSONANT_COUNT = 28;
  const code = title.trim().slice(-1).charCodeAt(0);
  if (!(code >= HANGUL_FIRST && code <= HANGUL_LAST)) return '을(를)';
  return (code - HANGUL_FIRST) % FINAL_CONSONANT_COUNT ? '을' : '를';
}

// ── 현황 ──

function buildSiteCardHtml(overview) {
  const specification = getPlatformSpecification(overview.platform);
  const {good = 0, ok = 0, poor = 0} = overview.efficiency_counts;
  const judgedCount = good + ok + poor;
  const goodPercent = judgedCount ? Math.round((good / judgedCount) * 100) : 0;
  const average = overview.average_name
    ? `${specification.averageLabel} ${overview.average_name}`
    : '';
  const efficiency = judgedCount
    ? `${getEfficiencyLabel('good')} ${goodPercent}%`
    : '리뷰 기록이 없습니다';
  return `
    <div class="card site-card site-${escapeHtml(overview.platform)}">
      <span class="hexagon hexagon-xl" aria-hidden="true">${escapeHtml(specification.shortLabel)}</span>
      <div class="site-card-main">
        <div class="site-card-head">
          <h2>${escapeHtml(specification.label)}</h2>
          <span class="number">${overview.solved_count.toLocaleString()}문제</span>
        </div>
        <span class="bar"><span style="width: ${goodPercent}%"></span></span>
        <div class="site-card-foot"><span>${escapeHtml(efficiency)}</span><span>${escapeHtml(average)}</span></div>
      </div>
    </div>`;
}

function renderOverview(container, data) {
  container.innerHTML = data.platforms.map(buildSiteCardHtml).join('');
  const pendingButton = document.getElementById('home-pending');
  pendingButton.classList.toggle('hidden', !data.pending_count);
  pendingButton.textContent = `리뷰를 기다리는 문제 ${data.pending_count}개`;
  renderHomeActivity(data);
}

function renderHomeActivity(data) {
  const container = document.getElementById('home-activity');
  const countByDate = countSubmissionsByDate(data.submission_times);
  const streakDays = countStreakDays(countByDate);
  const hasSubmittedToday = countByDate.has(getDateKey(getDayFromToday(0)));
  const heading = streakDays
    ? `${streakDays}일 연속으로 풀고 있습니다`
    : '오늘부터 다시 이어 가 보세요';
  const weekText = `이번 주 ${countWeekSubmissions(countByDate, 0)}회, 지난주 ${countWeekSubmissions(countByDate, -1)}회`;
  container.innerHTML = `
    <div class="card home-activity">
      <div>
        <h2>${heading}</h2>
        <p class="description">${weekText}</p>
        <p class="description">${hasSubmittedToday ? '오늘 제출했습니다' : '오늘은 아직 제출하지 않았습니다'}</p>
      </div>
      <div class="home-calendar">${buildActivityHtml(countByDate, data.activity_weeks)}</div>
    </div>`;
  bindActivityCaption(container);
}

// ── 문제 목록 ──

/** 홈 목록의 행 하나. sideHtml 은 이스케이프한 HTML 이다. 제목을 모르는 임시 저장본은 문제 이름만 보인다. */
function buildHomeRowHtml({key, problem, note, sideHtml = ''}) {
  return `
    <div class="item" data-key="${escapeHtml(key)}">
      ${buildHexagonHtml(problem.platform, problem)}
      <span class="item-main">
        <span class="item-title">${escapeHtml(problem.title || getProblemName(problem))}</span>
        <span class="item-note">${escapeHtml(note)}</span>
      </span>
      <span class="item-side">${sideHtml}${buildIconHtml('chevron')}</span>
    </div>`;
}

function buildReviewRowHtml(problem, note, sideHtml) {
  return buildHomeRowHtml({
    key: `${problem.platform}:${problem.problem_reference}`,
    problem,
    note,
    sideHtml,
  });
}

/** 행을 그리고 누르면 activate(항목) 을 부르게 한다. 항목이 없으면 안내 문구를 보인다.
 *  HOME_ROW_COUNT 개까지 보이고 나머지는 '모두 보기'를 누르면 펼친다. */
function renderHomeRows(container, items, buildRowHtml, activate, emptyText) {
  if (!items.length) {
    container.innerHTML = `<p class="empty-note">${escapeHtml(emptyText)}</p>`;
    return;
  }
  const isCollapsed =
    items.length > HOME_ROW_COUNT && !expandedHomeLists.has(container.id);
  container.innerHTML = `
    <div class="item-list">${items.map(buildRowHtml).join('')}</div>
    ${isCollapsed ? `<div class="home-more"><button type="button" class="btn-ghost">${items.length}개 모두 보기</button></div>` : ''}`;
  const rows = container.querySelectorAll('.item');
  rows.forEach((row, i) => {
    makeRowActivatable(row, () => activate(items[i]));
    row.classList.toggle('hidden', isCollapsed && i >= HOME_ROW_COUNT);
  });
  container.querySelector('.home-more')?.addEventListener('click', event => {
    expandedHomeLists.add(container.id);
    event.currentTarget.remove();
    rows.forEach(row => row.classList.remove('hidden'));
    rows[HOME_ROW_COUNT].focus();
  });
}

/** 문제 하나를 문제 풀이 창으로 연다. */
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
    problem: draft,
    note: `${language}, ${formatLocalMonthDayTime(draft.updated_at)}까지 씀`,
    sideHtml: `<button type="button" class="btn-ghost is-quiet" data-delete-draft="${escapeHtml(draft.draft_key)}">지우기</button>`,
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
    await postJson(
      `/api/drafts/${encodeURIComponent(button.dataset.deleteDraft)}`,
      {code: ''},
      '임시 저장본을 지우지 못했습니다.'
    );
  } catch (e) {
    button.disabled = false;
    alert(e.message);
    return;
  }
  refreshHome();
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
        `${problem.interval_days}일 뒤 복습, ${overdue}`,
        '<button type="button" class="btn-secondary btn-sm" data-row-action>복습함</button>'
      );
    },
    openHomeProblem,
    '오늘 복습할 문제가 없습니다.'
  );
  container.querySelectorAll('[data-row-action]').forEach((button, i) => {
    button.addEventListener('click', () =>
      finishRepeat(button, data.repeats[i])
    );
  });
}

async function finishRepeat(button, problem) {
  button.disabled = true;
  try {
    await fetchJsonOk(
      buildProblemUrl(
        '/api/repeats',
        problem.platform,
        problem.problem_reference
      ),
      {method: 'POST'},
      '복습을 기록하지 못했습니다.'
    );
  } catch (e) {
    button.disabled = false;
    alert(e.message);
    return;
  }
  refreshHome();
}

function renderRetryProblems(container, data) {
  renderHomeRows(
    container,
    data.problems,
    problem =>
      buildReviewRowHtml(
        problem,
        `${getProblemName(problem)}, ${formatLocalDate(problem.last_submitted)}`
      ),
    openHomeProblem,
    `${findEfficiency(RETRY_FILTERS.efficiency).label} 판정을 받은 문제가 없습니다.`
  );
}

function renderRecentReviews(container, data) {
  renderHomeRows(
    container,
    data.problems,
    problem =>
      buildReviewRowHtml(
        problem,
        [problem.complexity, formatLocalDate(problem.last_submitted)]
          .filter(Boolean)
          .join(', '),
        buildEfficiencyHtml(problem.last_efficiency, 'efficiency-label')
      ),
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
document
  .getElementById('home-pending')
  .addEventListener('click', () =>
    openHistoryTab({efficiency: PENDING_EFFICIENCY})
  );
