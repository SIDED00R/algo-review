const recommendButton = document.getElementById('recommend-btn');
recommendButton.dataset.label = '추천받기';
recommendButton.dataset.loadingLabel = '추천 계산 중...';

// 이번 세션에서 이미 본 문제 ID. `&exclude=` 쿼리스트링에 통째로 실리므로 상한을 둔다.
// Set 은 삽입 순서를 유지하므로 앞(오래된 것)부터 버린다.
const SHOWN_ID_LIMIT = 300;
const shownIds = new Set();

// 세대 토큰 — 플랫폼을 바꿔 연속 요청하면 늦게 온 이전 플랫폼 응답이 새 결과를 덮는다.
let recommendToken = 0;

function getRecommendPlatform() {
  return (
    document.getElementById('recommend-platform')?.value ||
    APPLICATION_METADATA.default_platform
  );
}

// 조건(플랫폼·분야·범위)을 바꾸면 이전 결과를 지운다 — 고른 조건과 화면이 다른 걸 가리키면 안 된다.
// 자동 재요청은 하지 않는다(추천은 외부 검색 API 를 여러 번 친다). notice 는 무엇이 바뀌었는지 알리는 문장이다.
function invalidateRecommend(notice) {
  const result = document.getElementById('recommend-result');
  if (!result.innerHTML.trim()) return;
  // 진행 중인 이전 요청을 무효화한다. 그 요청의 finally 는 토큰이 갈려
  // 버튼을 되돌리지 않으므로, 무효화한 쪽에서 버튼 상태도 함께 되돌린다.
  recommendToken++;
  setLoading(recommendButton, false);
  result.innerHTML = `<div class="alert alert-info">${notice} '추천받기'를 눌러주세요.</div>`;
}

// 분야 선택지 — 첫 선택지 '자동'(빈 값)은 서버가 약한 순서로 고른다.
function renderRecommendTags() {
  fillSelect(
    document.getElementById('recommend-tag'),
    [{value: '', label: '자동 (약한 분야부터)'}].concat(
      APPLICATION_METADATA.recommend_tags[getRecommendPlatform()]
    )
  );
}

// 범위 드롭다운 — 첫 선택지 '자동'(빈 값)은 평균 난이도로 서버가 정한다.
function renderRecommendRange() {
  const items = [{value: '', label: '자동'}].concat(
    getLevelItems(getRecommendPlatform())
  );
  for (const id of ['recommend-min', 'recommend-max']) {
    fillSelect(document.getElementById(id), items);
  }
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
  invalidateRecommend('난이도 범위를 바꿨습니다.');
}

document
  .getElementById('recommend-platform')
  ?.addEventListener('change', () => {
    shownIds.clear(); // 세션 캐시도 플랫폼별이다 — CF id 가 BOJ 요청의 exclude 로 나간다
    renderRecommendTags();
    renderRecommendRange();
    invalidateRecommend('플랫폼을 바꿨습니다.');
  });
document
  .getElementById('recommend-tag')
  .addEventListener('change', () => invalidateRecommend('분야를 바꿨습니다.'));
document
  .getElementById('recommend-min')
  .addEventListener('change', () => changeRecommendRange('min'));
document
  .getElementById('recommend-max')
  .addEventListener('change', () => changeRecommendRange('max'));
renderRecommendTags();
renderRecommendRange();

/** 추천 탭을 열고 그 분야로 바로 추천받는다. searchTag 는 recommend_tags 의 값이다. */
function openRecommendTab(platform, searchTag) {
  const platformSelect = document.getElementById('recommend-platform');
  platformSelect.value = platform;
  platformSelect.dispatchEvent(new Event('change'));
  document.getElementById('recommend-tag').value = searchTag;
  activateTab('recommend');
  fetchRecommendations();
}

function rememberShownId(id) {
  shownIds.add(String(id));
  while (shownIds.size > SHOWN_ID_LIMIT) {
    shownIds.delete(shownIds.values().next().value);
  }
}

async function fetchRecommendations(excludeIds = new Set()) {
  const result = document.getElementById('recommend-result');
  const token = ++recommendToken;
  setLoading(recommendButton, true);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 추천 문제를 검색 중입니다...</div>';

  try {
    const parameters = new URLSearchParams({platform: getRecommendPlatform()});
    if (excludeIds.size > 0)
      parameters.set('exclude', [...excludeIds].join(','));
    for (const name of ['tag', 'min', 'max']) {
      const value = document.getElementById(`recommend-${name}`).value;
      if (value) parameters.set(name, value);
    }
    const data = await fetchJsonOk(
      `/api/recommend?${parameters}`,
      undefined,
      '추천 실패'
    );
    if (token !== recommendToken) return;
    renderRecommendations(result, data);
  } catch (e) {
    if (token !== recommendToken) return;
    showError(result, e.message);
  } finally {
    if (token === recommendToken) setLoading(recommendButton, false);
  }
}

recommendButton.addEventListener('click', () => fetchRecommendations());

// 검색 실패 / 범위 안에 안 푼 문제 없음 / 기록 없음을 구분한다. 서버가 error 를 주면
// 그 이유를 그대로 보인다.
function buildEmptyRecommendationHtml(data) {
  if (data.error) {
    return `<div class="alert alert-error">${escapeHtml(data.error)} 잠시 후 다시 시도해주세요.</div>`;
  }
  if (data.empty_reason === 'no_match') {
    return `<div class="alert alert-info">
        ${escapeHtml(data.tier_range)} 범위에서 추천할 문제를 찾지 못했습니다. 범위를 넓혀 보세요.
      </div>`;
  }
  return `<div class="alert alert-info">
        아직 추천 데이터가 없습니다. 먼저 코드 리뷰를 몇 개 진행해보세요.
      </div>`;
}

function buildRecommendationSummaryHtml(data) {
  const specification = getPlatformSpecification(data.platform);
  const badgeClass = getDifficultyClass(
    data.platform,
    specification.roundAverageTier(data.average_tier)
  );
  return `
      <div class="box-header box-summary">
        <div class="summary-item">
          <div class="summary-label">현재 평균 레벨 (최근 30개)</div>
          <div class="summary-value">${buildTierBadgeHtml(badgeClass, escapeHtml(data.tier_name))}</div>
        </div>
        <div class="summary-item">
          <div class="summary-label">추천 난이도 범위</div>
          <div class="summary-value summary-value-sm">${escapeHtml(data.tier_range || '-')}</div>
        </div>
        <div class="summary-item">
          <div class="summary-label">${document.getElementById('recommend-tag').value ? '고른 분야' : '취약 태그'}</div>
          <div class="summary-value summary-value-sm">${escapeHtml((data.weak_tags || []).join(', '))}</div>
        </div>
      </div>${buildFeedbackStatusHtml(data.feedback)}`;
}

/** 지금까지 남긴 반응이 추천에 어떻게 쓰이는지. 남긴 반응이 없으면 비운다. */
function buildFeedbackStatusHtml({count, level_shift: levelShift}) {
  if (!count) return '';
  const direction = levelShift > 0 ? '높게' : '낮게';
  const shiftText = levelShift
    ? ` · 난이도 '자동'은 ${Math.abs(levelShift)}단계 ${direction} 잡습니다`
    : '';
  return `
      <div class="box-body feedback-status">
        <span class="hint">내 반응 ${count}개를 반영했습니다${shiftText}</span>
        <button type="button" id="recommend-feedback-clear" class="btn-ghost">반응 초기화</button>
      </div>`;
}

// ── 추천받은 문제에 남기는 반응 ── 반응을 남긴 문제는 다음 추천부터 빠진다.

function buildFeedbackButtonsHtml() {
  return APPLICATION_METADATA.recommend_feedbacks
    .map(
      feedback =>
        `<button type="button" class="btn-ghost" data-feedback="${escapeHtml(feedback.key)}">${escapeHtml(feedback.label)}</button>`
    )
    .join('');
}

function buildChosenFeedbackHtml(key) {
  const label = APPLICATION_METADATA.recommend_feedbacks.find(
    feedback => feedback.key === key
  ).label;
  return `<span>${escapeHtml(label)} · 다음 추천에 반영</span>
    <button type="button" class="btn-ghost" data-feedback="">되돌리기</button>`;
}

/** 반응 버튼을 눌렀을 때. 빈 값은 남긴 반응을 되돌리는 버튼이다. */
async function changeFeedback(button) {
  const box = button.closest('.problem-row-feedback');
  const {platform, ref} = button.closest('.problem-row').dataset;
  const key = button.dataset.feedback;
  button.disabled = true;
  try {
    if (key)
      await postJson(
        '/api/recommend/feedback',
        {platform, problem_reference: ref, feedback: key},
        '반응을 저장하지 못했습니다.'
      );
    else
      await fetchJsonOk(
        buildProblemUrl('/api/recommend/feedback', platform, ref),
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
    invalidateRecommend('반응을 모두 지웠습니다.');
  } catch (e) {
    alert(e.message);
  }
}

function buildRecommendationGroupsHtml(data) {
  let html = '';
  for (const recommendation of data.recommendations) {
    html += `<h3 class="group-strip"><span class="group-strip-name">${escapeHtml(recommendation.tag)}</span>
      ${recommendation.reason ? `<span class="group-strip-note">${escapeHtml(recommendation.reason)}</span>` : ''}</h3>`;
    for (const problem of recommendation.problems)
      html += buildProblemRowHtml(data.platform, problem, {
        sideHtml: `<span class="problem-row-feedback">${buildFeedbackButtonsHtml()}</span>${buildSaveButtonHtml(problem)}`,
      });
  }
  return html;
}

function renderRecommendations(container, data) {
  if (!data.recommendations || data.recommendations.length === 0) {
    container.innerHTML = buildEmptyRecommendationHtml(data);
    return;
  }

  // 상자 머리줄 = 요약(평균 레벨·범위·취약 태그), 본문 = 태그마다 회색 띠 + 문제 행.
  // 플랫폼 판정은 응답의 platform 필드 하나로 한다 — URL 부분문자열로 따로 판정하면
  // 같은 질의가 두 술어에서 다른 결과를 준다.
  container.innerHTML = `
    <div class="result-card box">${buildRecommendationSummaryHtml(data)}
      <div class="problem-list">${buildRecommendationGroupsHtml(data)}</div></div>
    <div class="action-row action-row-center">
      <button id="recommend-reset-btn" class="btn-secondary">다른 목록 추천받기</button>
    </div>`;

  for (const recommendation of data.recommendations) {
    for (const problem of recommendation.problems) {
      rememberShownId(problem.id);
    }
  }

  bindProblemClicks(container);
  bindSaveButtons(container);
  container.querySelectorAll('.problem-row-feedback').forEach(box => {
    box.addEventListener('click', event => {
      const button = event.target.closest('[data-feedback]');
      if (button) changeFeedback(button);
    });
  });
  document
    .getElementById('recommend-feedback-clear')
    ?.addEventListener('click', () => clearFeedback(data.platform));

  document
    .getElementById('recommend-reset-btn')
    .addEventListener('click', () => fetchRecommendations(new Set(shownIds)));
}
