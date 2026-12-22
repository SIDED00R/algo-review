let selectedStatisticsPlatform =
  APPLICATION_METADATA.default_statistics_platform;

const statisticsButton = document.getElementById('stats-btn');
statisticsButton.dataset.label = '통계 불러오기';
statisticsButton.dataset.loadingLabel = '집계 중...';

// 요청 세대 토큰 — 플랫폼을 연속으로 바꾸면 늦게 도착한 이전 플랫폼 응답이
// 새 토글 상태와 함께 렌더된다(fetch 시작 시점의 platform 으로 조회되므로).
let statisticsToken = 0;

async function loadStatistics() {
  const result = document.getElementById('stats-result');
  const platform = selectedStatisticsPlatform;
  const token = ++statisticsToken;
  setLoading(statisticsButton, true);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 불러오는 중...</div>';

  try {
    const data = await fetchJsonOk(
      `/api/stats?platform=${platform}`,
      undefined,
      '실패'
    );
    if (token !== statisticsToken) return;
    renderStatistics(result, data);
    loadWeaknesses(platform, token);
  } catch (e) {
    if (token !== statisticsToken) return;
    showError(result, e.message);
  } finally {
    if (token === statisticsToken) setLoading(statisticsButton, false);
  }
}

document.querySelectorAll('.btn-toggle[data-platform]').forEach(button => {
  button.addEventListener('click', () => {
    if (button.dataset.platform === selectedStatisticsPlatform) return;
    document
      .querySelectorAll('.btn-toggle[data-platform]')
      .forEach(toggleButton => {
        toggleButton.classList.remove('active');
        toggleButton.setAttribute('aria-pressed', 'false');
      });
    button.classList.add('active');
    button.setAttribute('aria-pressed', 'true');
    selectedStatisticsPlatform = button.dataset.platform;
    loadTierChart(selectedStatisticsPlatform);
    // 이미 결과가 떠 있으면 다시 받는다. loadStatistics 를 직접 부른다 — disabled 버튼은
    // click() 이 이벤트를 디스패치하지 않는다.
    if (document.getElementById('stats-result').innerHTML.trim())
      loadStatistics();
  });
});

statisticsButton.addEventListener('click', loadStatistics);

// 이보다 적게 푼 태그는 한두 번의 판정이 비율을 뒤집는다 — 약점으로 읽히지 않게 따로 묶는다.
const MIN_TAG_SOLVE_COUNT = 5;
const TAG_BAR_LIMIT = 15;

function buildTagBarHtml(tagStatistic) {
  const poorRatio =
    tagStatistic.total_count > 0
      ? tagStatistic.poor_count / tagStatistic.total_count
      : 0;
  const barColor =
    poorRatio > 0.6
      ? 'var(--bar-high)'
      : poorRatio > 0.3
        ? 'var(--bar-mid)'
        : 'var(--bar-low)';
  return `
      <div class="stat-bar-row stat-bar-link" data-tag="${escapeHtml(tagStatistic.tag)}"
        title="이 태그의 리뷰 기록 보기">
        <span class="stat-tag-name">${escapeHtml(tagStatistic.tag)}</span>
        <div class="stat-bar-wrap">
          <div class="stat-bar" style="width:${Math.round(poorRatio * 100)}%;background:${barColor}"></div>
        </div>
        <span class="stat-counts">✓${escapeHtml(String(tagStatistic.good_count))} ✗${escapeHtml(String(tagStatistic.poor_count))}</span>
      </div>`;
}

function buildTagBarsHtml(tagStatistics) {
  const hasEnough = tagStatistic =>
    tagStatistic.total_count >= MIN_TAG_SOLVE_COUNT;
  const buildBars = list =>
    list.slice(0, TAG_BAR_LIMIT).map(buildTagBarHtml).join('');
  const enough = tagStatistics.filter(hasEnough);
  const few = tagStatistics.filter(tagStatistic => !hasEnough(tagStatistic));
  const enoughHtml = enough.length
    ? buildBars(enough)
    : `<p class="hint">${MIN_TAG_SOLVE_COUNT}번 이상 푼 태그가 아직 없습니다.</p>`;
  if (!few.length) return enoughHtml;
  return `${enoughHtml}
      <details class="nested-toggle"${enough.length ? '' : ' open'}>
        <summary>
          <span class="toggle-arrow"><svg aria-hidden="true"><use href="#i-chevron" /></svg></span>
          <span class="hint">기록이 적은 태그 — ${MIN_TAG_SOLVE_COUNT}번보다 적게 풀어 비율이 아직 정확하지 않습니다</span>
        </summary>
        <div>${buildBars(few)}</div>
      </details>`;
}

// ── 반복되는 약점 ── 리뷰의 '개선할 점'을 서버가 유형으로 묶어 준다.
const WEAKNESS_ITEM_LIMIT = 20;

async function loadWeaknesses(platform, token) {
  const container = document.getElementById('stats-weaknesses');
  // 기록이 없으면 통계 자리에 안내만 있다.
  if (!container) return;
  try {
    const data = await fetchJsonOk(
      `/api/weaknesses?platform=${platform}`,
      undefined,
      '약점을 불러오지 못했습니다.'
    );
    if (token !== statisticsToken) return;
    renderWeaknesses(container, data.weaknesses);
  } catch (e) {
    if (token !== statisticsToken) return;
    showError(container, e.message);
  }
}

function buildWeaknessItemHtml(item) {
  return `
        <li>${escapeHtml(item.text)}
          <button type="button" class="btn-ghost" data-platform="${escapeHtml(item.platform)}"
            data-problem-ref="${escapeHtml(item.problem_reference)}">${escapeHtml(getProblemLabel(item))}. ${escapeHtml(item.title)}</button>
          <span class="hint">${escapeHtml(formatLocalDate(item.created_at))}</span>
        </li>`;
}

function buildWeaknessGroupHtml(group, highestCount) {
  const percent = Math.round((group.problem_count / highestCount) * 100);
  const hiddenCount = group.items.length - WEAKNESS_ITEM_LIMIT;
  return `
      <details class="weakness-group">
        <summary class="stat-bar-row">
          <span class="toggle-arrow"><svg aria-hidden="true"><use href="#i-chevron" /></svg></span>
          <span class="stat-tag-name">${escapeHtml(group.label)}</span>
          <span class="stat-bar-wrap"><span class="stat-bar stat-bar-count" style="width:${percent}%"></span></span>
          <span class="stat-counts">${group.problem_count}문제</span>
        </summary>
        <ul class="weakness-items">${group.items.slice(0, WEAKNESS_ITEM_LIMIT).map(buildWeaknessItemHtml).join('')}</ul>
        ${hiddenCount > 0 ? `<p class="hint">최근 ${WEAKNESS_ITEM_LIMIT}개만 보입니다. 이전 지적 ${hiddenCount}개가 더 있습니다.</p>` : ''}
      </details>`;
}

function renderWeaknesses(container, weaknesses) {
  if (!weaknesses.length) {
    container.innerHTML = '<p class="hint">아직 지적받은 점이 없습니다.</p>';
    return;
  }
  const highestCount = Math.max(
    ...weaknesses.map(group => group.problem_count)
  );
  container.innerHTML = weaknesses
    .map(group => buildWeaknessGroupHtml(group, highestCount))
    .join('');
  container.querySelectorAll('[data-problem-ref]').forEach(button => {
    button.addEventListener('click', () =>
      openReviewModal(button.dataset.platform, button.dataset.problemRef)
    );
  });
}

function buildRecentHistoryRowsHtml(platform, history) {
  return history
    .map(review => {
      const tierLabel = buildTierBadgeHtml(
        getDifficultyClass(platform, review.tier),
        escapeHtml(review.tier_name)
      );
      return `<tr>
      <td><a href="${escapeHtml(getProblemUrl(review))}" target="_blank" rel="noopener noreferrer">${escapeHtml(getProblemLabel(review))}. ${escapeHtml(review.title)}</a></td>
      <td>${tierLabel}</td>
      <td class="${getEfficiencyClass(review.efficiency)}">${escapeHtml(getEfficiencyLabel(review.efficiency))}</td>
      <td class="td-dim">${escapeHtml(formatLocalDate(review.created_at))}</td>
    </tr>`;
    })
    .join('');
}

function buildAverageLevelHtml(data) {
  const specification = getPlatformSpecification(data.platform);
  return specification.averageMonospace
    ? `<span class="mono">${escapeHtml(data.average_tier_name)}</span>`
    : buildTierBadgeHtml(
        getDifficultyClass(
          data.platform,
          specification.roundAverageTier(data.average_tier)
        ),
        escapeHtml(data.average_tier_name)
      );
}

function renderStatistics(container, data) {
  if (!data.tag_statistics || data.tag_statistics.length === 0) {
    container.innerHTML =
      '<div class="alert alert-info">아직 데이터가 없습니다.</div>';
    return;
  }

  const levelLabel = getPlatformSpecification(data.platform).averageLabel;
  container.innerHTML = `
    <div class="result-card">
      <div class="summary-grid">
        <div class="summary-item">
          <div class="summary-label">리뷰한 문제 수</div>
          <div class="summary-value">${escapeHtml(String(data.total_reviews))}개</div>
        </div>
        <div class="summary-item">
          <div class="summary-label">${levelLabel}</div>
          <div class="summary-value">${buildAverageLevelHtml(data)}</div>
        </div>
      </div>
      <h3 class="section-title">반복되는 약점</h3>
      <div id="stats-weaknesses">
        <p class="hint"><span class="spinner"></span> 불러오는 중...</p>
      </div>
      <h3 class="section-title section-title-gap">태그별 취약도 (빨간색일수록 취약, 누르면 기록 보기)</h3>
      ${buildTagBarsHtml(data.tag_statistics)}
      <h3 class="section-title section-title-gap">최근 풀이 기록</h3>
      ${
        data.history.length === 0
          ? '<p class="hint">최근 기록이 없습니다.</p>'
          : `<table class="history-table">
            <thead><tr><th>문제</th><th>난이도</th><th>평가</th><th>날짜</th></tr></thead>
            <tbody>${buildRecentHistoryRowsHtml(data.platform, data.history)}</tbody>
          </table>`
      }
    </div>`;
  container.querySelectorAll('[data-tag]').forEach(row => {
    makeRowActivatable(row, () =>
      openHistoryTab({platform: data.platform, tag: row.dataset.tag})
    );
  });
}
