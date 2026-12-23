// 추천 탭 — 사이트마다 고른 문제를 카드로 보이고, 쉬움·어려움 같은 반응을 받아 다음 추천에 쓴다.
// 저장한 문제(나중에 풀기)도 여기서 본다.
const recommendButton = document.getElementById('recommend-btn');
recommendButton.dataset.label = '다시 추천받기';
recommendButton.dataset.loadingLabel = '고르는 중...';
const recommendResult = document.getElementById('recommend-result');

// 이번 세션에서 이미 본 문제 ID. `&exclude=` 쿼리스트링에 통째로 실리므로 상한을 둔다.
// Set 은 삽입 순서를 유지하므로 앞(오래된 것)부터 버린다.
const SHOWN_ID_LIMIT = 300;
const shownIds = new Set();

const SAVED_VIEW = 'saved';
// 보고 있는 탭 — 플랫폼이거나 SAVED_VIEW 다. 추천 조건은 recommendPlatform 의 것이다.
let recommendPlatform = APPLICATION_METADATA.default_statistics_platform;
let recommendView = recommendPlatform;
// 화면에 그려 둔 추천의 플랫폼. 탭을 다시 열 때 그대로 보인다.
let shownRecommendPlatform = null;

// 세대 토큰 — 탭이나 조건을 바꿔 연속 요청하면 늦게 온 응답이 새 결과를 덮는다.
let recommendToken = 0;

function renderRecommendViews(savedCount = 0) {
  const views = APPLICATION_METADATA.platforms.map(platform => ({
    key: platform.id,
    label: getPlatformLabel(platform.id),
  }));
  views.push({
    key: SAVED_VIEW,
    label: `저장한 문제${savedCount ? ` ${savedCount}` : ''}`,
  });
  const container = document.getElementById('recommend-views');
  const hadFocus = container.contains(document.activeElement);
  const buttons = views.map(view => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tab';
    button.dataset.view = view.key;
    button.textContent = view.label;
    button.addEventListener('click', () => showRecommendView(view.key));
    return button;
  });
  container.replaceChildren(...buttons);
  markRecommendView();
  if (hadFocus) container.querySelector('.tab.active').focus();
}

function markRecommendView() {
  const buttons = [...document.querySelectorAll('#recommend-views .tab')];
  markActiveButton(
    buttons,
    buttons.find(button => button.dataset.view === recommendView)
  );
  const isSavedView = recommendView === SAVED_VIEW;
  recommendButton.classList.toggle('hidden', isSavedView);
  document
    .getElementById('recommend-conditions')
    .classList.toggle('hidden', isSavedView);
}

function showRecommendView(view) {
  recommendView = view;
  markRecommendView();
  if (view !== SAVED_VIEW && view !== recommendPlatform)
    setRecommendPlatform(view);
  shownRecommendPlatform = null;
  loadRecommendations();
}

/** 추천 탭을 열 때 부른다. 그려 둔 추천은 그대로 두고, 저장한 문제 개수만 다시 읽는다. */
function loadRecommendations() {
  loadSavedProblems();
  if (recommendView !== SAVED_VIEW && shownRecommendPlatform !== recommendView)
    fetchRecommendations();
}

// ── 추천 조건 ──

function setRecommendPlatform(platform) {
  recommendPlatform = platform;
  shownIds.clear(); // 본 문제도 플랫폼별이다 — CF id 가 BOJ 요청의 exclude 로 나간다
  // 첫 선택지(빈 값)는 서버가 약한 순서와 평균 난이도로 정한다.
  fillSelect(
    document.getElementById('recommend-tag'),
    [{value: '', label: '약한 태그 자동'}].concat(
      APPLICATION_METADATA.recommend_tags[platform]
    )
  );
  for (const [id, label] of [
    ['recommend-min', '최소 난이도 자동'],
    ['recommend-max', '최대 난이도 자동'],
  ])
    fillSelect(
      document.getElementById(id),
      [{value: '', label}].concat(getLevelItems(platform))
    );
}

// 최소 > 최대가 되면 반대쪽을 끌어 맞춘다 — 서버는 그런 요청을 400 으로 돌려준다.
function changeRecommendRange(end) {
  const minSelect = document.getElementById('recommend-min');
  const maxSelect = document.getElementById('recommend-max');
  if (
    minSelect.value &&
    maxSelect.value &&
    Number(minSelect.value) > Number(maxSelect.value)
  ) {
    if (end === 'min') maxSelect.value = minSelect.value;
    else minSelect.value = maxSelect.value;
  }
  fetchRecommendations();
}

/** 추천 탭을 열고 그 분야로 바로 추천받는다. searchTag 는 recommend_tags 의 값이다. */
function openRecommendTab(platform, searchTag) {
  recommendView = platform;
  setRecommendPlatform(platform);
  document.getElementById('recommend-tag').value = searchTag;
  shownRecommendPlatform = null;
  markRecommendView();
  activateTab('recommend');
}

/** 추천 탭의 추천을 연다. 저장한 문제를 보고 있었으면 추천으로 되돌린다. */
function openRecommendations() {
  recommendView = recommendPlatform;
  markRecommendView();
  activateTab('recommend');
}

/** 추천 탭의 저장한 문제를 연다. */
function openSavedProblems() {
  recommendView = SAVED_VIEW;
  shownRecommendPlatform = null;
  markRecommendView();
  activateTab('recommend');
}

function rememberShownId(id) {
  shownIds.add(String(id));
  while (shownIds.size > SHOWN_ID_LIMIT) {
    shownIds.delete(shownIds.values().next().value);
  }
}

async function fetchRecommendations(excludeIds = new Set()) {
  const token = ++recommendToken;
  // 저장한 문제로 옮긴 뒤에 온 추천은 그 목록을 덮으므로 버린다.
  const isStale = () =>
    token !== recommendToken || recommendView === SAVED_VIEW;
  setLoading(recommendButton, true);
  recommendResult.innerHTML =
    '<div class="empty-note"><span class="spinner"></span> 문제를 고르는 중...</div>';

  try {
    const parameters = {
      platform: recommendPlatform,
      exclude: [...excludeIds].join(','),
    };
    for (const name of ['tag', 'min', 'max'])
      parameters[name] = document.getElementById(`recommend-${name}`).value;
    const data = await fetchJsonOk(
      `/api/recommend?${buildListQuery(parameters)}`,
      undefined,
      '추천을 불러오지 못했습니다.'
    );
    if (isStale()) return;
    shownRecommendPlatform = data.platform;
    renderRecommendations(data);
  } catch (e) {
    if (isStale()) return;
    showError(recommendResult, e.message);
  } finally {
    if (token === recommendToken) setLoading(recommendButton, false);
  }
}

// ── 추천 결과 ──

// 문제 목록이 아직 없음 / 범위 안에 안 푼 문제 없음 / 기록 없음을 구분한다.
function buildEmptyRecommendationHtml(data) {
  if (data.error) {
    return `<div class="alert alert-error">${escapeHtml(data.error)}</div>`;
  }
  if (data.empty_reason === 'no_match') {
    return `<p class="empty-note">${escapeHtml(data.tier_range)} 범위에서 추천할 문제를 찾지 못했습니다. 범위를 넓혀 보세요.</p>`;
  }
  return '<p class="empty-note">아직 추천할 근거가 없습니다. 코드 리뷰를 몇 개 받거나 풀이 기록을 가져와 주세요.</p>';
}

/** 무엇을 보고 골랐는지와, 지금까지 남긴 반응이 어떻게 쓰이는지. */
function buildRecommendationSummaryHtml(data) {
  const {count, level_shift: levelShift} = data.feedback;
  const shiftText = levelShift
    ? ` 난이도는 ${Math.abs(levelShift)}단계 ${levelShift > 0 ? '높게' : '낮게'} 잡습니다.`
    : '';
  const feedbackHtml = count
    ? `<span>반응 ${count}개를 반영했습니다.${shiftText}</span>
       <button type="button" id="recommend-feedback-clear" class="btn-ghost">반응 모두 지우기</button>`
    : '';
  const averageText = data.average_name
    ? `최근 30문제 평균은 ${data.average_name}이고, `
    : '';
  return `
    <p class="hint notice-row">
      <span>${escapeHtml(averageText)}${escapeHtml(data.tier_range)}에서 골랐습니다.</span>
      ${feedbackHtml}
    </p>`;
}

function buildFeedbackButtonsHtml() {
  return APPLICATION_METADATA.recommend_feedbacks
    .map(
      feedback =>
        `<button type="button" class="btn-secondary btn-sm" data-feedback="${escapeHtml(feedback.key)}">${escapeHtml(feedback.label)}</button>`
    )
    .join('');
}

/** 문제 카드 하나. note 는 문제 번호 뒤에 잇는 말이고, actionsHtml 은 풀기 옆에 놓는 버튼이다. */
function buildProblemCardHtml(problem, {note = '', actionsHtml = ''}) {
  return `
    <div class="card problem-card" ${buildProblemAttributes(problem.platform, problem)}>
      ${buildHexagonHtml(problem.platform, problem, 'hexagon-lg')}
      <div>
        <h3>${escapeHtml(problem.title)}</h3>
        <p class="desc">${escapeHtml(getProblemName(problem) + note)}</p>
      </div>
      ${buildSaveButtonHtml(problem)}
      <div class="problem-card-actions">
        <button type="button" class="btn-primary btn-sm" data-open-problem>풀기</button>
        <span class="problem-card-feedback">${actionsHtml}</span>
      </div>
    </div>`;
}

function bindProblemCards(container) {
  container.querySelectorAll('.problem-card').forEach(card => {
    const {platform, reference, title, tier} = card.dataset;
    card
      .querySelector('[data-open-problem]')
      .addEventListener('click', () =>
        openProblemModal(platform, reference, title, tier)
      );
  });
  bindSaveButtons(container);
}

/** 태그 하나의 줄 — 태그 이름과 고른 이유, 그 아래 추천한 문제들. */
function buildRecommendedTagHtml({tag, reason, problems}) {
  const actionsHtml = buildFeedbackButtonsHtml();
  return `
    <section class="tag-row">
      <div class="tag-row-head">
        <h2>${escapeHtml(tag)}</h2>
        <span class="desc">${escapeHtml(reason)}</span>
      </div>
      <div class="problem-cards">${problems
        .map(problem => buildProblemCardHtml(problem, {actionsHtml}))
        .join('')}</div>
    </section>`;
}

function renderRecommendations(data) {
  if (!data.recommendations?.length) {
    recommendResult.innerHTML = buildEmptyRecommendationHtml(data);
    return;
  }
  for (const {problems} of data.recommendations)
    problems.forEach(problem => rememberShownId(problem.problem_reference));
  recommendResult.innerHTML =
    buildRecommendationSummaryHtml(data) +
    data.recommendations.map(buildRecommendedTagHtml).join('');

  bindProblemCards(recommendResult);
  recommendResult.querySelectorAll('.problem-card-feedback').forEach(box => {
    box.addEventListener('click', event => {
      const button = event.target.closest('[data-feedback]');
      if (button) changeFeedback(button);
    });
  });
  document
    .getElementById('recommend-feedback-clear')
    ?.addEventListener('click', () => clearFeedback(data.platform));
}

// ── 추천받은 문제에 남기는 반응 ── 반응을 남긴 문제는 다음 추천부터 빠진다.

function buildChosenFeedbackHtml(key) {
  const label = APPLICATION_METADATA.recommend_feedbacks.find(
    feedback => feedback.key === key
  ).label;
  return `<span class="hint">${escapeHtml(label)}, 다음 추천에 반영합니다</span>
    <button type="button" class="btn-ghost" data-feedback="">되돌리기</button>`;
}

/** 반응 버튼을 눌렀을 때. 빈 값은 남긴 반응을 되돌리는 버튼이다. */
async function changeFeedback(button) {
  const box = button.closest('.problem-card-feedback');
  const {platform, reference} = button.closest('.problem-card').dataset;
  const key = button.dataset.feedback;
  button.disabled = true;
  try {
    if (key)
      await postJson(
        '/api/recommend/feedback',
        {platform, problem_reference: reference, feedback: key},
        '반응을 저장하지 못했습니다.'
      );
    else
      await fetchJsonOk(
        buildProblemUrl('/api/recommend/feedback', platform, reference),
        {method: 'DELETE'},
        '반응을 되돌리지 못했습니다.'
      );
    box.innerHTML = key
      ? buildChosenFeedbackHtml(key)
      : buildFeedbackButtonsHtml();
    box.querySelector('button').focus();
  } catch (e) {
    button.disabled = false;
    alert(e.message);
  }
}

async function clearFeedback(platform) {
  if (!confirm('남긴 반응을 모두 지울까요? 빠졌던 문제가 다시 추천됩니다.'))
    return;
  try {
    await fetchJsonOk(
      `/api/recommend/feedback/${encodeURIComponent(platform)}`,
      {method: 'DELETE'},
      '반응을 지우지 못했습니다.'
    );
    if (recommendView === platform) fetchRecommendations();
  } catch (e) {
    alert(e.message);
  }
}

// ── 저장한 문제 ──

async function loadSavedProblems() {
  try {
    const {problems} = await fetchJsonOk(
      '/api/saved-problems',
      undefined,
      '저장한 문제를 불러오지 못했습니다.'
    );
    rememberSavedProblems(problems);
    renderRecommendViews(problems.length);
    if (recommendView === SAVED_VIEW) renderSavedProblems(problems);
  } catch (e) {
    if (recommendView === SAVED_VIEW) showError(recommendResult, e.message);
  }
}

function renderSavedProblems(problems) {
  if (!problems.length) {
    recommendResult.innerHTML =
      '<p class="empty-note">저장한 문제가 없습니다. 추천이나 문제 목록에서 책갈피를 누르면 여기에 모입니다.</p>';
    return;
  }
  recommendResult.innerHTML = `
    <h2 class="visually-hidden">저장한 문제</h2>
    <div class="problem-cards">${problems
      .map(problem =>
        buildProblemCardHtml(problem, {
          note: `, ${formatLocalDate(problem.created_at)}에 저장`,
        })
      )
      .join('')}</div>`;
  bindProblemCards(recommendResult);
}

document.addEventListener('saved-problems-changed', () => {
  if (document.getElementById('tab-recommend').classList.contains('active'))
    loadSavedProblems();
});

recommendButton.addEventListener('click', () =>
  fetchRecommendations(new Set(shownIds))
);
document
  .getElementById('recommend-tag')
  .addEventListener('change', () => fetchRecommendations());
document
  .getElementById('recommend-min')
  .addEventListener('change', () => changeRecommendRange('min'));
document
  .getElementById('recommend-max')
  .addEventListener('change', () => changeRecommendRange('max'));
setRecommendPlatform(recommendPlatform);
renderRecommendViews();
