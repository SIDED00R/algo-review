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

// 기본 안내 문구는 index.html 이 정본이다 — 여기에 복제하면 둘이 갈린다. 되돌리지 않으면
// 라이브러리 안내문이 "기록 없음" 자리에 그대로 남는다.
let _defaultEmptyText = null;

/** 차트를 숨기고 안내 문구를 띄운다. text 를 생략하면 기본 문구로 되돌린다. */
function showChartMessage(text) {
  const emptyElement = document.getElementById('tier-chart-empty');
  if (_defaultEmptyText === null)
    _defaultEmptyText = emptyElement.textContent.trim();
  document.getElementById('tier-chart').classList.add('hidden');
  emptyElement.textContent = text || _defaultEmptyText;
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

/** 날짜마다 그날까지의 레이팅 한 점({x: 날짜, y: 레이팅}). */
function computeRatingPoints(history) {
  // 서버가 문제당 첫 등장 한 점씩, created_at 오름차순으로 준다(db.get_tier_history).
  // 여기서 다시 거르지 않는다 — 같은 규칙을 두 곳에 두면 한쪽만 바뀌어 갈린다.
  const reviewsByDate = {};
  history.forEach(review => {
    const date = formatLocalDate(review.created_at);
    if (!reviewsByDate[date]) reviewsByDate[date] = [];
    reviewsByDate[date].push(review);
  });

  const sortedTiers = []; // 내림차순 정렬, 상위 20% 계산용
  const recentTiers = []; // 최근 10문제 큐
  const ratingPoints = [];
  for (const date of Object.keys(reviewsByDate).sort()) {
    for (const review of reviewsByDate[date]) {
      insertDescending(sortedTiers, review.tier);
      recentTiers.push(review.tier);
      if (recentTiers.length > TREND_WINDOW) recentTiers.shift();
    }
    ratingPoints.push({x: date, y: calculateRating(sortedTiers, recentTiers)});
  }
  return ratingPoints;
}

function readChartColors() {
  const readCssVariable = name =>
    getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return {
    gridColor: readCssVariable('--line'),
    textColor: readCssVariable('--fg-dim'),
    lineColor: readCssVariable('--chart-line'),
  };
}

function buildRatingDataset(ratingPoints, lineColor) {
  const root = document.documentElement;
  return {
    label: '내 레이팅',
    data: ratingPoints,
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

// 티어 경계를 눈금으로 쓰되 너무 붙은 것은 버린다 —
// 그러지 않으면 축 하단에서 Bronze/Unrated 라벨이 겹쳐 읽을 수 없다.
function keepSpacedTierTicks(scale) {
  const minGap = scale.max * 0.07;
  const keptTicks = [];
  const tickValues = RATING_TIERS.map(tier => tier.min);
  for (const value of tickValues.sort((first, second) => first - second)) {
    if (value > scale.max + 20) continue;
    if (keptTicks.length && value - keptTicks[keptTicks.length - 1] < minGap)
      continue;
    keptTicks.push(value);
  }
  scale.ticks = keptTicks.map(value => ({value}));
}

function buildScaleOptions(ratingPoints, colors) {
  const maxScore = ratingPoints.length
    ? Math.max(...ratingPoints.map(point => point.y))
    : 50;
  const yMax = Math.max(maxScore * 1.2, 50);
  const tickLabels = Object.fromEntries(
    RATING_TIERS.map(tier => [tier.min, tier.label])
  );
  return {
    x: {
      type: 'time',
      time: {unit: 'day', displayFormats: {day: 'MM/dd'}},
      ticks: {color: colors.textColor, maxTicksLimit: 10, maxRotation: 0},
      grid: {color: colors.gridColor},
    },
    y: {
      min: 0,
      suggestedMax: yMax,
      afterBuildTicks: keepSpacedTierTicks,
      ticks: {
        color: colors.textColor,
        callback: value => tickLabels[value] ?? '',
      },
      grid: {color: colors.gridColor},
    },
  };
}

function buildTierChartConfig(ratingPoints, colors) {
  return {
    type: 'line',
    data: {datasets: [buildRatingDataset(ratingPoints, colors.lineColor)]},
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
            label: ctx => {
              const score = Math.round(ctx.parsed.y);
              return `레이팅: ${score} (${getTierLabel(score)})`;
            },
          },
        },
      },
      scales: buildScaleOptions(ratingPoints, colors),
    },
  };
}

function renderTierChart(history) {
  document.getElementById('tier-chart').classList.remove('hidden');
  document.getElementById('tier-chart-empty').classList.add('hidden');
  const ratingPoints = computeRatingPoints(history);

  if (typeof Chart === 'undefined') {
    showChartMessage(
      '차트 라이브러리를 불러오지 못했습니다. 새로고침해 주세요.'
    );
    return;
  }

  const ctx = document.getElementById('tier-chart').getContext('2d');
  tierChartInstance = new Chart(
    ctx,
    buildTierChartConfig(ratingPoints, readChartColors())
  );
}

// 세대 토큰 — 없으면 연속 호출 둘이 destroy 를 건너뛴 뒤 같은 canvas 에서
// "Canvas is already in use" 가 난다.
let _chartToken = 0;

async function loadTierChart() {
  const token = ++_chartToken;
  if (tierChartInstance) {
    tierChartInstance.destroy();
    tierChartInstance = null;
  }
  try {
    // fetchJsonOk 를 쓴다 — res.ok 를 안 보면 503(온디맨드 DB 정지)이 빈 배열로 흘러
    // "기록이 없습니다"로 표시되고 사용자가 장애를 알 수 없다.
    const data = await fetchJsonOk(
      '/api/tier-history',
      undefined,
      '성장 곡선 로딩 실패'
    );
    if (token !== _chartToken) return;
    const history = data.history || [];

    if (!history.length) {
      showChartMessage();
      return;
    }
    renderTierChart(history);
  } catch (e) {
    if (token !== _chartToken) return;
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
