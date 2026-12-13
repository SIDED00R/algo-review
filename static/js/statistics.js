let selectedStatisticsPlatform =
  APPLICATION_METADATA.default_statistics_platform;

const statisticsButton = document.getElementById('stats-btn');
statisticsButton.dataset.label = '통계 불러오기';
statisticsButton.dataset.loadingLabel = '집계 중...';

// 요청 세대 토큰 — 플랫폼을 연속으로 바꾸면 늦게 도착한 이전 플랫폼 응답이
// 새 토글 상태와 함께 렌더된다(fetch 시작 시점의 platform 으로 조회되므로).
let _statisticsToken = 0;

async function loadStatistics() {
  const result = document.getElementById('stats-result');
  const platform = selectedStatisticsPlatform;
  const token = ++_statisticsToken;
  setLoading(statisticsButton, true);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 불러오는 중...</div>';

  try {
    const data = await fetchJsonOk(
      `/api/stats?platform=${platform}`,
      undefined,
      '실패'
    );
    if (token !== _statisticsToken) return;
    renderStatistics(result, data);
  } catch (e) {
    if (token !== _statisticsToken) return;
    showError(result, e.message);
  } finally {
    if (token === _statisticsToken) setLoading(statisticsButton, false);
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
    // 이미 결과가 떠 있으면 다시 받는다. loadStatistics 를 직접 부른다 — disabled 버튼은
    // click() 이 이벤트를 디스패치하지 않는다.
    if (document.getElementById('stats-result').innerHTML.trim())
      loadStatistics();
  });
});

statisticsButton.addEventListener('click', loadStatistics);

function buildTagBarsHtml(tagStatistics) {
  return tagStatistics
    .slice(0, 15)
    .map(tagStatistic => {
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
      <div class="stat-bar-row">
        <span class="stat-tag-name" title="${escapeHtml(tagStatistic.tag)}">${escapeHtml(tagStatistic.tag)}</span>
        <div class="stat-bar-wrap">
          <div class="stat-bar" style="width:${Math.round(poorRatio * 100)}%;background:${barColor}"></div>
        </div>
        <span class="stat-counts">✓${escapeHtml(String(tagStatistic.good_count))} ✗${escapeHtml(String(tagStatistic.poor_count))}</span>
      </div>`;
    })
    .join('');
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
      <h3 class="section-title">태그별 취약도 (빨간색일수록 취약)</h3>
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
}
