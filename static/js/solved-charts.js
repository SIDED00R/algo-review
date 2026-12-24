// 통계의 푼 문제 그림 — 난이도별 도넛과 숫자표, 달마다·주마다 푼 문제 수.

// 도넛의 반지름과 둘레. 선 굵기는 pages.css 가 정하고, 칸 사이는 SEGMENT_GAP 만큼 띄운다.
const DONUT_RADIUS = 70;
const DONUT_LENGTH = 2 * Math.PI * DONUT_RADIUS;
const SEGMENT_GAP = 2.5;
const UNKNOWN_LEVEL_NAME = '난이도 없음';

const MONTH_COUNT = 12;
const WEEK_COUNT = 12;

// ── 난이도별 푼 문제 ──

/** 등급마다 이름, 푼 문제 수, 단계별 개수. 푼 문제가 없는 등급은 뺀다. levels 는 [{level, count}] 다. */
function countSolvedByGroup(platform, levels) {
  const groups = getLevelGroups(platform).map(group => {
    const groupLevels = levels.filter(
      ({level}) => findLevelGroup(platform, level)?.key === group.key
    );
    return {
      group,
      name: group.label,
      levelClass:
        getPlatformSpecification(platform).levelClassPrefix + group.key,
      count: sumCounts(groupLevels),
      stepCounts: getLevels(platform)
        .filter(level => level.group === group.key)
        .map(
          ({value}) =>
            groupLevels.find(({level}) => level === value)?.count || 0
        ),
    };
  });
  groups.push({
    name: UNKNOWN_LEVEL_NAME,
    levelClass: '',
    count: sumCounts(levels.filter(({level}) => !level)),
    stepCounts: [],
  });
  return groups.filter(({count}) => count);
}

const sumCounts = levels => levels.reduce((sum, {count}) => sum + count, 0);

function buildDonutHtml(groups, totalCount) {
  let turn = 0;
  const segments = groups.map(({name, levelClass, count}) => {
    const length = (count / totalCount) * DONUT_LENGTH;
    const visibleLength = groups.length > 1 ? length - SEGMENT_GAP : length;
    const percent = Math.round((count / totalCount) * 100);
    const segment = `<circle class="${levelClass}" cx="100" cy="100" r="${DONUT_RADIUS}" transform="rotate(-90 100 100)"
      stroke-dasharray="${Math.max(visibleLength, 1)} ${DONUT_LENGTH}" stroke-dashoffset="${-turn}"><title>${escapeHtml(name)} ${count}문제, ${percent}%</title></circle>`;
    turn += length;
    return segment;
  });
  return `
    <svg class="donut" viewBox="12 12 176 176" role="img" aria-label="푼 문제 ${totalCount}개">
      ${segments.join('')}
      <text class="donut-total" x="100" y="103">${totalCount.toLocaleString()}</text>
      <text class="donut-unit" x="100" y="124">문제</text>
    </svg>`;
}

/** 등급의 난이도 구간. 등급 하나가 난이도 하나인 사이트(LeetCode)에는 없다. */
function buildLevelRangeText(group) {
  if (!group || group.low === group.high) return '';
  return group.high ? `${group.low}~${group.high}` : `${group.low} 이상`;
}

function buildLevelTableHtml(platform, groups) {
  // 백준은 한 등급이 다섯 단계라 단계마다 센 수를, 나머지는 난이도 구간을 보인다.
  const hasSteps = platform === 'boj';
  const stepCount = getLevels('boj').length / getLevelGroups('boj').length;
  const stepNumbers = Array.from({length: stepCount}, (_, i) => stepCount - i);
  const headHtml = hasSteps
    ? stepNumbers.map(step => `<th scope="col">${step}</th>`).join('')
    : `<th scope="col">${platform === 'codeforces' ? '레이팅' : ''}</th>`;
  const rowsHtml = groups.map(
    ({group, name, levelClass, count, stepCounts}) => {
      const middleHtml = hasSteps
        ? stepNumbers.map((_, i) => `<td>${stepCounts[i] ?? ''}</td>`).join('')
        : `<td>${buildLevelRangeText(group)}</td>`;
      return `<tr>
      <th scope="row"><span class="level-mark ${levelClass}"></span>${escapeHtml(name)}</th>
      ${middleHtml}<td class="level-total">${count.toLocaleString()}</td></tr>`;
    }
  );
  return `
    <table class="level-table">
      <thead><tr><td></td>${headHtml}<th scope="col">${hasSteps ? '합계' : '문제'}</th></tr></thead>
      <tbody>${rowsHtml.join('')}</tbody>
    </table>`;
}

function renderSolvedLevels(
  container,
  {platform, levels, solved_count: totalCount}
) {
  if (!totalCount) {
    container.innerHTML = '<p class="empty-note">푼 문제가 없습니다.</p>';
    return;
  }
  const groups = countSolvedByGroup(platform, levels);
  container.innerHTML = `
    <div class="level-summary">
      ${buildDonutHtml(groups, totalCount)}
      ${buildLevelTableHtml(platform, groups)}
    </div>`;
}

// ── 달마다·주마다 푼 문제 ──

/** 이번 달까지 MONTH_COUNT 개의 달마다 푼 문제 수. [{label, title, count}] */
function countSolvedByMonth(countByDate) {
  const today = new Date();
  return Array.from({length: MONTH_COUNT}, (_, i) => {
    const month = new Date(
      today.getFullYear(),
      today.getMonth() - MONTH_COUNT + 1 + i
    );
    const prefix = getDateKey(month).slice(0, 7);
    const count = [...countByDate]
      .filter(([date]) => date.startsWith(prefix))
      .reduce((sum, [, dayCount]) => sum + dayCount, 0);
    const label = `${month.getMonth() + 1}월`;
    return {label, title: `${month.getFullYear()}년 ${label}`, count};
  });
}

/** 이번 주까지 WEEK_COUNT 개의 주마다 푼 문제 수. 한 주는 달력과 같이 일요일에 시작한다. */
function countSolvedByWeek(countByDate) {
  return Array.from({length: WEEK_COUNT}, (_, i) => {
    const weekOffset = i - WEEK_COUNT + 1;
    const firstDay = getDayFromToday(getWeekStartOffset(weekOffset));
    const label = `${firstDay.getMonth() + 1}/${firstDay.getDate()}`;
    return {
      label,
      title: `${label}부터 한 주`,
      count: countWeekSubmissions(countByDate, weekOffset),
    };
  });
}

function buildCountChartConfig(type, periods, style) {
  const dataset =
    type === 'bar'
      ? {
          backgroundColor: style.lineColor,
          borderRadius: style.barRadiusPixels,
          maxBarThickness: 24,
        }
      : {
          borderColor: style.lineColor,
          backgroundColor: convertHexToRgba(style.lineColor, 0.12),
          borderWidth: style.lineWidthPixels,
          pointRadius: style.pointRadiusPixels,
          pointHoverRadius: style.pointHoverRadiusPixels,
          pointBackgroundColor: style.lineColor,
          fill: true,
        };
  const options = buildChartOptions(
    style,
    {
      x: {},
      y: {beginAtZero: true, ticks: {precision: 0, maxTicksLimit: 5}},
    },
    context => `${context.parsed.y}문제`
  );
  options.plugins.tooltip.callbacks.title = ([item]) =>
    periods[item.dataIndex].title;
  return {
    type,
    data: {
      labels: periods.map(period => period.label),
      datasets: [{...dataset, data: periods.map(period => period.count)}],
    },
    options,
  };
}

/** 달·주 그래프. 푼 날을 모르는 문제(가져온 기록)는 셀 수 없어 그 수를 알린다. */
function renderSolvedPeriods({
  solved_times: solvedTimes,
  solved_count: totalCount,
}) {
  const countByDate = countSubmissionsByDate(solvedTimes);
  const unknownCount = totalCount - solvedTimes.length;
  document.getElementById('statistics-months-note').textContent = unknownCount
    ? `푼 날을 모르는 ${unknownCount.toLocaleString()}문제는 뺐습니다`
    : '';
  document.getElementById('statistics-weeks-note').textContent =
    `최근 ${WEEK_COUNT}주`;
  drawChart('statistics-months', style =>
    buildCountChartConfig('bar', countSolvedByMonth(countByDate), style)
  );
  drawChart('statistics-weeks', style =>
    buildCountChartConfig('line', countSolvedByWeek(countByDate), style)
  );
}
