// 통계 탭 — 자주 막히는 태그, 난이도별 푼 문제, 달·주 그래프, 반복되는 약점은 사이트마다, 제출 달력은 세 사이트를 합쳐 보인다.
// 난이도 변화 그래프는 tier-chart.js, 푼 문제 그림은 solved-charts.js 가 그린다.
const statisticsStatus = document.getElementById('statistics-status');
const statisticsBody = document.getElementById('statistics-body');
const statisticsPlatformButtons = [
  ...document.querySelectorAll('#tab-stats [data-platform]'),
];

// 통계 달력의 주 수. 반쪽 너비의 카드에 가로 스크롤 없이 들어간다.
const STATISTICS_CALENDAR_WEEK_COUNT = 34;

// 이보다 적게 푼 태그는 한두 번의 판정이 비율을 뒤집는다 — 약점으로 읽히지 않게 따로 묶는다.
const MIN_TAG_SOLVE_COUNT = 5;
const TAG_ROW_LIMIT = 12;

const WEAKNESS_ITEM_LIMIT = 20;

let selectedStatisticsPlatform =
  APPLICATION_METADATA.default_statistics_platform;

// 요청 세대 토큰 — 플랫폼을 연속으로 바꾸면 늦게 도착한 이전 플랫폼 응답이
// 새 탭 상태와 함께 렌더된다(fetch 시작 시점의 platform 으로 조회되므로).
let statisticsToken = 0;

async function loadStatistics() {
  const platform = selectedStatisticsPlatform;
  const token = ++statisticsToken;
  let data;
  try {
    data = await fetchJsonOk(
      `/api/stats?platform=${platform}`,
      undefined,
      '통계를 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== statisticsToken) return;
    statisticsBody.classList.add('hidden');
    showError(statisticsStatus, e.message);
    return;
  }
  if (token !== statisticsToken) return;
  statisticsStatus.classList.add('hidden');
  // 그래프와 달력은 보이는 자리에 그려야 크기를 잰다.
  statisticsBody.classList.remove('hidden');
  renderTagStatistics(document.getElementById('statistics-tags'), data);
  renderSolvedLevels(document.getElementById('statistics-levels'), data);
  renderSolvedPeriods(data);
  loadActivity(token);
  loadTierChart(platform);
  loadWeaknesses(platform, token);
}

statisticsPlatformButtons.forEach(button => {
  button.addEventListener('click', () => {
    if (button.dataset.platform === selectedStatisticsPlatform) return;
    selectedStatisticsPlatform = button.dataset.platform;
    markActiveButton(statisticsPlatformButtons, button);
    loadStatistics();
  });
});

async function loadActivity(token) {
  const container = document.getElementById('statistics-activity');
  let data;
  try {
    data = await fetchJsonOk(
      '/api/overview',
      undefined,
      '제출 기록을 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== statisticsToken) return;
    showError(container, e.message);
    return;
  }
  if (token !== statisticsToken) return;
  container.innerHTML = buildActivityHtml(
    countSubmissionsByDate(data.submission_times),
    STATISTICS_CALENDAR_WEEK_COUNT
  );
  bindActivityCaption(container);
}

// ── 자주 막히는 태그 ──

const getPoorRatio = tagStatistic =>
  tagStatistic.total_count
    ? tagStatistic.poor_count / tagStatistic.total_count
    : 0;

const hasEnoughSolves = ({total_count: count}) => count >= MIN_TAG_SOLVE_COUNT;

/** 그 태그로 추천받을 때의 검색 키. 추천은 핵심 태그만 다뤄 나머지는 없다. */
function findRecommendTag(platform, tag) {
  return APPLICATION_METADATA.recommend_tags[platform].find(
    ({value, label}) => value === tag || label === tag
  )?.value;
}

function buildTagRowHtml(platform, tagStatistic) {
  const {tag, total_count: totalCount, poor_count: poorCount} = tagStatistic;
  const percent = Math.round(getPoorRatio(tagStatistic) * 100);
  const recommendTag = findRecommendTag(platform, tag);
  const recommendHtml = recommendTag
    ? `<button type="button" class="btn-ghost" data-recommend-tag="${escapeHtml(recommendTag)}">추천</button>`
    : '';
  return `
    <tr>
      <td class="cell-title"><button type="button" class="cell-link" data-tag="${escapeHtml(tag)}" title="이 태그의 기록 보기">${escapeHtml(tag)}</button></td>
      <td class="is-narrow is-optional">${totalCount}번</td>
      <td class="is-narrow">${poorCount}번</td>
      <td><span class="share"><span class="bar"><span style="width:${percent}%"></span></span>${percent}%</span></td>
      <td class="is-narrow is-end">${recommendHtml}</td>
    </tr>`;
}

function buildTagTableHtml(platform, tagStatistics) {
  const rowsHtml = [...tagStatistics]
    .sort(
      (first, second) =>
        getPoorRatio(second) - getPoorRatio(first) ||
        second.total_count - first.total_count
    )
    .slice(0, TAG_ROW_LIMIT)
    .map(tagStatistic => buildTagRowHtml(platform, tagStatistic))
    .join('');
  return `
    <div class="table-scroll">
      <table class="table">
        <thead><tr>
          <th>태그</th><th class="is-optional">리뷰</th><th>${escapeHtml(getEfficiencyLabel('poor'))}</th><th>비율</th>
          <th><span class="visually-hidden">추천받기</span></th>
        </tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>`;
}

function renderTagStatistics(container, {platform, tag_statistics: tags}) {
  if (!tags.length) {
    container.innerHTML =
      '<p class="empty-note">리뷰를 받으면 태그마다 막힌 비율이 보입니다.</p>';
    return;
  }
  const enoughTags = tags.filter(hasEnoughSolves);
  const fewTags = tags.filter(tag => !hasEnoughSolves(tag));
  const enoughHtml = enoughTags.length
    ? buildTagTableHtml(platform, enoughTags)
    : `<p class="empty-note">${MIN_TAG_SOLVE_COUNT}번 이상 리뷰받은 태그가 아직 없습니다.</p>`;
  const fewHtml = fewTags.length
    ? `<details class="few-tags"${enoughTags.length ? '' : ' open'}>
        <summary>리뷰가 ${MIN_TAG_SOLVE_COUNT}번보다 적어 비율이 정확하지 않은 태그</summary>
        ${buildTagTableHtml(platform, fewTags)}
      </details>`
    : '';
  container.innerHTML = enoughHtml + fewHtml;
  container.querySelectorAll('[data-tag]').forEach(button => {
    button.addEventListener('click', () =>
      openHistoryTab({platform, tag: button.dataset.tag})
    );
  });
  container.querySelectorAll('[data-recommend-tag]').forEach(button => {
    button.addEventListener('click', () =>
      openRecommendTab(platform, button.dataset.recommendTag)
    );
  });
}

// ── 반복되는 약점 ── 리뷰의 '개선할 점'을 서버가 유형으로 묶어 준다.

async function loadWeaknesses(platform, token) {
  const container = document.getElementById('statistics-weaknesses');
  let data;
  try {
    data = await fetchJsonOk(
      `/api/weaknesses?platform=${platform}`,
      undefined,
      '약점을 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== statisticsToken) return;
    showError(container, e.message);
    return;
  }
  if (token !== statisticsToken) return;
  renderWeaknesses(container, data.weaknesses);
}

function buildWeaknessItemHtml(item) {
  return `
        <li>${escapeHtml(item.text)}
          <button type="button" class="btn-ghost" data-weakness-platform="${escapeHtml(item.platform)}"
            data-weakness-reference="${escapeHtml(item.problem_reference)}">${escapeHtml(item.title)}</button>
          <span class="hint">${escapeHtml(formatLocalDate(item.created_at))}</span>
        </li>`;
}

function buildWeaknessGroupHtml(group, highestCount) {
  const percent = Math.round((group.problem_count / highestCount) * 100);
  const hiddenCount = group.items.length - WEAKNESS_ITEM_LIMIT;
  return `
      <details class="weakness">
        <summary>
          <span class="weakness-name">${escapeHtml(group.label)}</span>
          <span class="bar"><span style="width:${percent}%"></span></span>
          <span class="number">${group.problem_count}문제</span>
        </summary>
        <ul class="points">${group.items.slice(0, WEAKNESS_ITEM_LIMIT).map(buildWeaknessItemHtml).join('')}</ul>
        ${hiddenCount > 0 ? `<p class="hint">최근 ${WEAKNESS_ITEM_LIMIT}개만 보입니다. 이전 지적이 ${hiddenCount}개 더 있습니다.</p>` : ''}
      </details>`;
}

function renderWeaknesses(container, weaknesses) {
  if (!weaknesses.length) {
    container.innerHTML =
      '<p class="empty-note">아직 지적받은 점이 없습니다.</p>';
    return;
  }
  const highestCount = Math.max(
    ...weaknesses.map(group => group.problem_count)
  );
  container.innerHTML = weaknesses
    .map(group => buildWeaknessGroupHtml(group, highestCount))
    .join('');
  container.querySelectorAll('[data-weakness-reference]').forEach(button => {
    const {weaknessPlatform, weaknessReference} = button.dataset;
    button.addEventListener('click', () =>
      openReviewModal(weaknessPlatform, weaknessReference)
    );
  });
}
