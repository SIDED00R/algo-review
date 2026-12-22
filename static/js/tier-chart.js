// 통계 탭의 난이도 그래프. 백준은 아래 공식으로 만든 레이팅, Codeforces·LeetCode 는 최근에 푼 문제들의 평균 난이도다.
//
// 커스텀 레이팅 공식:
//   base   = avg(top 20% tiers) × 60           (티어 상한 30 → 사실상 최대 1800, 별도 캡 없음)
//   volume = round(400 × (1 − 0.99^N))         max  400  (N≈460 수렴)
//   trend  = (avg of last 10 tiers − avg_top20) × 8  ±200
//   rating = base + volume + trend

const RATING_TIERS = [
  {min: 2200, label: 'Master'},
  {min: 1700, label: 'Ruby'},
  {min: 1200, label: 'Diamond'},
  {min: 750, label: 'Platinum'},
  {min: 380, label: 'Gold'},
  {min: 120, label: 'Silver'},
  {min: 30, label: 'Bronze'},
  {min: 0, label: 'Unrated'},
];
const TREND_WINDOW = 10;

function getTierLabel(score) {
  for (const {min, label} of RATING_TIERS) {
    if (score >= min) return label;
  }
  return 'Unrated';
}

// CSS 변수는 hex 로 오므로 면적 채우기용 알파를 붙이려면 변환이 필요하다
function convertHexToRgba(hex, alpha) {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return hex;
  const color = parseInt(match[1], 16);
  return `rgba(${(color >> 16) & 255}, ${(color >> 8) & 255}, ${color & 255}, ${alpha})`;
}

let tierChartInstance = null;

/** 차트를 숨기고 안내 문구를 띄운다. */
function showChartMessage(text) {
  const emptyElement = document.getElementById('tier-chart-empty');
  document.getElementById('tier-chart').classList.add('hidden');
  emptyElement.textContent = text;
  emptyElement.classList.remove('hidden');
}

function insertDescending(sortedTiers, tier) {
  let low = 0,
    high = sortedTiers.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (sortedTiers[middle] >= tier) low = middle + 1;
    else high = middle;
  }
  sortedTiers.splice(low, 0, tier);
}

/** 지금까지 푼 티어로 파일 머리의 레이팅 공식을 계산한다. */
function calculateRating(sortedTiers, recentTiers) {
  const solvedCount = sortedTiers.length;
  const topCount = Math.max(1, Math.floor(solvedCount * 0.2));
  const topTiers = sortedTiers.slice(0, topCount);
  const averageTopTier =
    topTiers.reduce((sum, tier) => sum + tier, 0) / topCount;

  const base = averageTopTier * 60;
  const volume = Math.round(400 * (1 - Math.pow(0.99, solvedCount)));

  const averageRecentTier =
    recentTiers.reduce((sum, tier) => sum + tier, 0) / recentTiers.length;
  const trend = Math.max(
    -200,
    Math.min(200, Math.round((averageRecentTier - averageTopTier) * 8))
  );
  return Math.round(base + volume + trend);
}

/** 푼 난이도의 최근 TREND_WINDOW 개 평균. */
function calculateRecentAverage(sortedLevels, recentLevels) {
  return (
    recentLevels.reduce((sum, level) => sum + level, 0) / recentLevels.length
  );
}

/** 날짜마다 그날까지의 값 한 점({x: 날짜, y: 값}). calculate 는 (내림차순 난이도 전부, 최근 10문제) 로 값을 낸다. */
function computeChartPoints(history, calculate) {
  // 서버가 문제당 첫 등장 한 점씩, created_at 오름차순으로 준다(db.get_tier_history).
  // 여기서 다시 거르지 않는다 — 같은 규칙을 두 곳에 두면 한쪽만 바뀌어 갈린다.
  const reviewsByDate = {};
  history.forEach(review => {
    const date = formatLocalDate(review.created_at);
    if (!reviewsByDate[date]) reviewsByDate[date] = [];
    reviewsByDate[date].push(review);
  });

  const sortedLevels = []; // 내림차순 정렬, 상위 20% 계산용
  const recentLevels = []; // 최근 10문제 큐
  const points = [];
  for (const date of Object.keys(reviewsByDate).sort()) {
    for (const review of reviewsByDate[date]) {
      insertDescending(sortedLevels, review.level);
      recentLevels.push(review.level);
      if (recentLevels.length > TREND_WINDOW) recentLevels.shift();
    }
    points.push({x: date, y: calculate(sortedLevels, recentLevels)});
  }
  return points;
}

/** 난이도 등급표를 세로축 눈금으로. */
function buildLevelTicks(platform) {
  return getLevelGroups(platform).map(group => ({
    min: group.low,
    label: group.label,
  }));
}

// 플랫폼마다 그리는 값이 다르다. minimum 은 세로축 바닥, headroom 은 가장 높은 점 위에 두는 여백이다.
const CHART_SPECIFICATIONS = {
  boj: {
    title: '레이팅 변화',
    description:
      '백준 리뷰 기준 — 상위 20% 문제 평균 난이도 기반 레이팅입니다. 풀이량이 보조 지표로 가산됩니다.',
    seriesLabel: '내 레이팅',
    calculate: calculateRating,
    ticks: RATING_TIERS,
    minimum: 0,
    getMaximum: highest => Math.max(highest * 1.2, 50),
    formatValue: value =>
      `레이팅: ${Math.round(value)} (${getTierLabel(value)})`,
  },
  codeforces: {
    title: '난이도 변화',
    description: `Codeforces 리뷰 기준 — 최근에 푼 ${TREND_WINDOW}문제의 평균 레이팅입니다.`,
    seriesLabel: '푼 문제 평균 레이팅',
    calculate: calculateRecentAverage,
    ticks: buildLevelTicks('codeforces'),
    minimum: getLevels('codeforces')[0].value,
    // 가장 넓은 등급(Newbie 800~1199)만큼 띄워 다음 등급 경계가 늘 보이게 한다.
    getMaximum: highest => highest + 400,
    formatValue: value => `평균 레이팅: ${Math.round(value)}`,
  },
  leetcode: {
    title: '난이도 변화',
    description: `LeetCode 리뷰 기준 — 최근에 푼 ${TREND_WINDOW}문제의 평균 난이도입니다 (Easy 1, Medium 2, Hard 3).`,
    seriesLabel: '푼 문제 평균 난이도',
    calculate: calculateRecentAverage,
    ticks: buildLevelTicks('leetcode'),
    minimum: getLevels('leetcode')[0].value,
    getMaximum: () => getLevels('leetcode').at(-1).value,
    formatValue: value => `평균 난이도: ${value.toFixed(1)}`,
  },
};

function readChartColors() {
  const readCssVariable = name =>
    getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return {
    gridColor: readCssVariable('--line'),
    textColor: readCssVariable('--fg-dim'),
    lineColor: readCssVariable('--chart-line'),
  };
}

function buildChartDataset(specification, points, lineColor) {
  const root = document.documentElement;
  return {
    label: specification.seriesLabel,
    data: points,
    borderColor: lineColor,
    // 면적도 데이터다 — 토큰 색에서 투명도만 낮춰 쓴다
    backgroundColor: convertHexToRgba(lineColor, 0.1),
    // 선 두께·점 크기·글자 크기도 토큰(tokens.css)에서 읽는다.
    borderWidth: readCssPixels(root, '--bw-2'),
    pointRadius: readCssPixels(root, '--chart-point'),
    pointHoverRadius: readCssPixels(root, '--chart-point-hover'),
    fill: true,
    stepped: 'after',
  };
}

// 등급 경계를 눈금으로 쓰되 너무 붙은 것은 버린다 —
// 그러지 않으면 축 하단에서 Bronze/Unrated 라벨이 겹쳐 읽을 수 없다.
function keepSpacedTicks(scale, ticks) {
  const minGap = (scale.max - scale.min) * 0.07;
  const keptTicks = [];
  const tickValues = ticks.map(tick => tick.min);
  for (const value of tickValues.sort((first, second) => first - second)) {
    if (value > scale.max) continue;
    if (keptTicks.length && value - keptTicks[keptTicks.length - 1] < minGap)
      continue;
    keptTicks.push(value);
  }
  scale.ticks = keptTicks.map(value => ({value}));
}

function buildScaleOptions(specification, points, colors) {
  const highest = Math.max(...points.map(point => point.y));
  const tickLabels = Object.fromEntries(
    specification.ticks.map(tick => [tick.min, tick.label])
  );
  return {
    x: {
      type: 'time',
      time: {unit: 'day', displayFormats: {day: 'MM/dd'}},
      ticks: {color: colors.textColor, maxTicksLimit: 10, maxRotation: 0},
      grid: {color: colors.gridColor},
    },
    y: {
      min: specification.minimum,
      suggestedMax: specification.getMaximum(highest),
      afterBuildTicks: scale => keepSpacedTicks(scale, specification.ticks),
      ticks: {
        color: colors.textColor,
        callback: value => tickLabels[value] ?? '',
      },
      grid: {color: colors.gridColor},
    },
  };
}

function buildTierChartConfig(specification, points, colors) {
  return {
    type: 'line',
    data: {
      datasets: [buildChartDataset(specification, points, colors.lineColor)],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {mode: 'index', intersect: false},
      plugins: {
        legend: {
          labels: {
            color: colors.textColor,
            font: {size: readCssPixels(document.documentElement, '--fs-xs')},
          },
        },
        tooltip: {
          callbacks: {
            label: ctx => specification.formatValue(ctx.parsed.y),
          },
        },
      },
      scales: buildScaleOptions(specification, points, colors),
    },
  };
}

function renderTierChart(specification, history) {
  document.getElementById('tier-chart').classList.remove('hidden');
  document.getElementById('tier-chart-empty').classList.add('hidden');
  const points = computeChartPoints(history, specification.calculate);

  if (typeof Chart === 'undefined') {
    showChartMessage(
      '차트 라이브러리를 불러오지 못했습니다. 새로고침해 주세요.'
    );
    return;
  }

  const ctx = document.getElementById('tier-chart').getContext('2d');
  tierChartInstance = new Chart(
    ctx,
    buildTierChartConfig(specification, points, readChartColors())
  );
}

// 세대 토큰 — 없으면 연속 호출 둘이 destroy 를 건너뛴 뒤 같은 canvas 에서
// "Canvas is already in use" 가 난다.
let chartToken = 0;

async function loadTierChart(platform) {
  const token = ++chartToken;
  const specification = CHART_SPECIFICATIONS[platform];
  document.getElementById('tier-chart-title').textContent = specification.title;
  document.getElementById('tier-chart-description').textContent =
    specification.description;
  if (tierChartInstance) {
    tierChartInstance.destroy();
    tierChartInstance = null;
  }
  try {
    // fetchJsonOk 를 쓴다 — res.ok 를 안 보면 503(온디맨드 DB 정지)이 빈 배열로 흘러
    // "기록이 없습니다"로 표시되고 사용자가 장애를 알 수 없다.
    const data = await fetchJsonOk(
      `/api/tier-history?platform=${platform}`,
      undefined,
      '성장 곡선 로딩 실패'
    );
    if (token !== chartToken) return;
    const history = data.history || [];

    if (!history.length) {
      const {label} = getPlatformSpecification(platform);
      showChartMessage(
        `난이도를 아는 ${label} 리뷰 기록이 없습니다. ${label} 문제를 리뷰하면 그래프가 표시됩니다.`
      );
      return;
    }
    renderTierChart(specification, history);
  } catch (e) {
    if (token !== chartToken) return;
    showChartMessage(e.message || '성장 곡선을 불러오지 못했습니다.');
  }
}

/** 테마 색만 새 토큰 값으로 바꾼다. 데이터는 그대로다. */
function recolorTierChart() {
  const chart = tierChartInstance;
  if (!chart) return;
  const {gridColor, textColor, lineColor} = readChartColors();

  chart.data.datasets[0].borderColor = lineColor;
  chart.data.datasets[0].backgroundColor = convertHexToRgba(lineColor, 0.1);
  chart.options.plugins.legend.labels.color = textColor;
  for (const axis of [chart.options.scales.x, chart.options.scales.y]) {
    axis.ticks.color = textColor;
    axis.grid.color = gridColor;
  }
  chart.update('none');
}

// 테마 변경을 감시해 축·그리드·범례 **색만** 갱신한다 — loadTierChart() 를 다시 부르면
// /api/tier-history 를 재요청하고, 탭이 비활성일 때 0×0 canvas 에 차트를 재생성한다.
new MutationObserver(recolorTierChart).observe(document.documentElement, {
  attributes: true,
  attributeFilter: ['data-theme'],
});
