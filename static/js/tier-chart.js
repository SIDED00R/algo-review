// 통계 탭의 난이도 그래프. 백준은 이 앱이 정한 레이팅, Codeforces·LeetCode 는 최근에 푼 문제들의 평균 난이도다.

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
// 가장 넓은 등급의 폭. 맨 위 등급은 끝이 없어 뺀다.
const WIDEST_CODEFORCES_GROUP = Math.max(
  ...getLevelGroups('codeforces')
    .filter(({high}) => high !== null)
    .map(({low, high}) => high - low + 1)
);
// 플랫폼마다 그리는 값이 다르다. minimum 은 세로축 바닥이고, getMaximum 은 가장 높은 점을 받아 세로축 꼭대기를 정한다.
const CHART_SPECIFICATIONS = {
  boj: {
    title: '레이팅 변화',
    description: '가장 어려운 20% 문제와 푼 문제 수로 계산',
    calculate: calculateRating,
    ticks: RATING_TIERS,
    minimum: 0,
    getMaximum: highest => Math.max(highest * 1.2, 50),
    formatValue: value =>
      `레이팅 ${Math.round(value)} (${getTierLabel(value)})`,
  },
  codeforces: {
    title: '난이도 변화',
    description: `최근에 푼 ${TREND_WINDOW}문제의 평균 레이팅`,
    calculate: calculateRecentAverage,
    ticks: buildLevelTicks('codeforces'),
    minimum: getLevels('codeforces')[0].value,
    // 가장 넓은 등급만큼 띄워 다음 등급 경계가 늘 보이게 한다.
    getMaximum: highest => highest + WIDEST_CODEFORCES_GROUP,
    formatValue: value => `평균 레이팅 ${Math.round(value)}`,
  },
  leetcode: {
    title: '난이도 변화',
    description: `최근에 푼 ${TREND_WINDOW}문제의 평균 난이도`,
    calculate: calculateRecentAverage,
    ticks: buildLevelTicks('leetcode'),
    minimum: getLevels('leetcode')[0].value,
    getMaximum: () => getLevels('leetcode').at(-1).value,
    formatValue: value =>
      `평균 난이도 ${value.toFixed(1)} (${getLevels('leetcode')
        .map(level => `${level.label} ${level.value}`)
        .join(', ')})`,
  },
};

// 세대 토큰 — 플랫폼을 연속으로 바꾸면 늦게 온 이전 플랫폼 응답이 새 그래프를 덮는다.
let chartToken = 0;

function getTierLabel(score) {
  for (const {min, label} of RATING_TIERS) {
    if (score >= min) return label;
  }
  return 'Unrated';
}

/** 그래프 대신 안내 문구를 보인다. 빈 문구면 그래프 자리를 되돌린다. */
function showChartMessage(text) {
  const emptyElement = document.getElementById('tier-chart-empty');
  // 그래프 도구를 불러오지 못하면 canvas 가 없다 — canvas 를 거치지 않고 앞의 그래프 자리를 숨긴다.
  emptyElement.previousElementSibling.classList.toggle('hidden', Boolean(text));
  emptyElement.textContent = text;
  emptyElement.classList.toggle('hidden', !text);
}

function insertDescending(sortedTiers, tier) {
  let low = 0;
  let high = sortedTiers.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (sortedTiers[middle] >= tier) low = middle + 1;
    else high = middle;
  }
  sortedTiers.splice(low, 0, tier);
}

/** 백준 레이팅. 가장 어려운 20% 의 평균 티어 × 60 에, 푼 문제 수에 따른 점수(최대 400)와 최근 문제가 그 평균보다
 *  어렵거나 쉬운 정도(±200)를 더한다. 티어가 30 까지라 앞의 값은 1800 을 넘지 않는다. */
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

/** 날짜마다 그날까지의 값 한 점({x: 날짜, y: 값}). calculate 는 (내림차순 난이도 전부, 최근 TREND_WINDOW 문제) 로 값을 낸다. */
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
  const recentLevels = []; // 최근 TREND_WINDOW 문제 큐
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

// 등급 경계를 눈금으로 쓰되 너무 붙은 것은 버린다 —
// 그러지 않으면 축 하단에서 Bronze/Unrated 라벨이 겹쳐 읽을 수 없다.
function keepSpacedTicks(scale, ticks) {
  const minGap = (scale.max - scale.min) * 0.07;
  const keptTicks = [];
  const tickValues = ticks.map(tick => tick.min);
  for (const value of tickValues.sort((first, second) => first - second)) {
    if (value > scale.max) continue;
    if (keptTicks.length && value - keptTicks[keptTicks.length - 1] < minGap) {
      continue;
    }
    keptTicks.push(value);
  }
  scale.ticks = keptTicks.map(value => ({value}));
}

function buildTierScales(specification, points) {
  const highest = Math.max(...points.map(point => point.y));
  const tickLabels = Object.fromEntries(
    specification.ticks.map(tick => [tick.min, tick.label])
  );
  return {
    x: {
      type: 'time',
      time: {
        unit: 'day',
        tooltipFormat: 'yyyy-MM-dd',
        displayFormats: {day: 'M/d'},
      },
      ticks: {maxTicksLimit: 8},
    },
    y: {
      min: specification.minimum,
      suggestedMax: specification.getMaximum(highest),
      afterBuildTicks: scale => keepSpacedTicks(scale, specification.ticks),
      ticks: {callback: value => tickLabels[value] ?? ''},
    },
  };
}

function buildTierChartConfig(specification, points, style) {
  const dataset = {
    data: points,
    borderColor: style.lineColor,
    backgroundColor: convertHexToRgba(style.lineColor, 0.12),
    borderWidth: style.lineWidthPixels,
    pointRadius: style.pointRadiusPixels,
    pointHoverRadius: style.pointHoverRadiusPixels,
    fill: true,
    stepped: 'after',
  };
  return {
    type: 'line',
    data: {datasets: [dataset]},
    options: buildChartOptions(
      style,
      buildTierScales(specification, points),
      context => specification.formatValue(context.parsed.y)
    ),
  };
}

async function loadTierChart(platform) {
  const token = ++chartToken;
  const specification = CHART_SPECIFICATIONS[platform];
  document.getElementById('tier-chart-title').textContent = specification.title;
  document.getElementById('tier-chart-description').textContent =
    specification.description;
  let data;
  try {
    data = await fetchJsonOk(
      `/api/tier-history?platform=${platform}`,
      undefined,
      '난이도 변화를 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== chartToken) return;
    showChartMessage(e.message);
    return;
  }
  if (token !== chartToken) return;
  if (!data.history.length) {
    destroyChart('tier-chart');
    showChartMessage('난이도를 아는 문제를 리뷰받으면 그래프가 보입니다.');
    return;
  }
  showChartMessage('');
  const points = computeChartPoints(data.history, specification.calculate);
  drawChart('tier-chart', style =>
    buildTierChartConfig(specification, points, style)
  );
}
