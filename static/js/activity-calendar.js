// 제출 달력 — 한 열이 일요일에 시작하는 한 주고, 마지막 열이 이번 주다. 홈과 통계가 함께 쓴다.

// 달력 칸 색 단계가 시작하는 하루 제출 수. 단계 색은 tokens.css 의 --activity-1~4 다.
const ACTIVITY_LEVEL_STARTS = [1, 2, 3, 5];
const WEEKDAY_NAMES = ['일', '월', '화', '수', '목', '금', '토'];

/** 날짜(YYYY-MM-DD, 보는 사람의 시간대) → 제출 수. */
function countSubmissionsByDate(submissionTimes) {
  const countByDate = new Map();
  submissionTimes.forEach(time => {
    const date = formatLocalDate(time);
    countByDate.set(date, (countByDate.get(date) || 0) + 1);
  });
  return countByDate;
}

/** 오늘에서 dayOffset 일 떨어진 날. 하루를 24시간으로 더하면 일광 절약 시간제에서 날짜가 밀린다. */
function getDayFromToday(dayOffset) {
  const today = new Date();
  return new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate() + dayOffset
  );
}

/** 그날의 YYYY-MM-DD. 보는 사람의 시간대를 쓴다. */
function getDateKey(day) {
  return formatLocalDate(day.toISOString());
}

/** 제출이 이어진 날 수. 오늘 아직 제출하지 않았으면 어제까지 센다. */
function countStreakDays(countByDate) {
  let dayOffset = countByDate.has(getDateKey(getDayFromToday(0))) ? 0 : -1;
  let streakDays = 0;
  while (countByDate.has(getDateKey(getDayFromToday(dayOffset)))) {
    streakDays++;
    dayOffset--;
  }
  return streakDays;
}

/** 그 주 일요일이 오늘에서 떨어진 날 수. weekOffset 은 이번 주가 0, 지난주가 -1 이다. */
function getWeekStartOffset(weekOffset) {
  return weekOffset * 7 - new Date().getDay();
}

function countWeekSubmissions(countByDate, weekOffset) {
  const firstDayOffset = getWeekStartOffset(weekOffset);
  return WEEKDAY_NAMES.reduce((sum, _, i) => {
    const date = getDateKey(getDayFromToday(firstDayOffset + i));
    return sum + (countByDate.get(date) || 0);
  }, 0);
}

function getActivityLevel(count) {
  return ACTIVITY_LEVEL_STARTS.filter(start => count >= start).length;
}

function buildActivityWeekHtml(countByDate, weekOffset) {
  const firstDayOffset = getWeekStartOffset(weekOffset);
  const days = WEEKDAY_NAMES.map((_, i) => getDayFromToday(firstDayOffset + i));
  // 1일이 든 주 위에 달 이름을 쓴다. 이번 주는 글자가 달력 오른쪽으로 넘쳐 뺀다.
  const monthStart = days.find(day => day.getDate() === 1);
  const monthLabel =
    monthStart && weekOffset < 0 ? `${monthStart.getMonth() + 1}월` : '';
  const cells = days.map((day, i) => {
    if (firstDayOffset + i > 0) return '<span></span>';
    const date = getDateKey(day);
    const count = countByDate.get(date) || 0;
    return `<span class="activity-cell activity-${getActivityLevel(count)}"
      data-caption="${date} (${WEEKDAY_NAMES[i]}) 제출 ${count}회"></span>`;
  });
  return `<span class="activity-month">${monthLabel}</span>${cells.join('')}`;
}

/** 달력에 그린 날만 센 한 줄 요약. 서버는 달력보다 며칠 앞의 제출까지 준다. */
function buildActivitySummary(countByDate, weekCount) {
  const firstDate = getDateKey(
    getDayFromToday(getWeekStartOffset(1 - weekCount))
  );
  const counts = [...countByDate]
    .filter(([date]) => date >= firstDate)
    .map(([, count]) => count);
  const totalCount = counts.reduce((sum, count) => sum + count, 0);
  const period = weekCount >= 52 ? '1년' : `${weekCount}주`;
  return `최근 ${period} 동안 ${counts.length}일, ${totalCount}회 제출`;
}

function buildActivityHtml(countByDate, weekCount) {
  const summary = buildActivitySummary(countByDate, weekCount);
  // 글자가 붙지 않게 하루씩 걸러 월·수·금만 쓴다.
  const weekdayLabels = WEEKDAY_NAMES.map(
    (name, i) => `<span class="activity-weekday">${i % 2 ? name : ''}</span>`
  );
  const weeks = Array.from({length: weekCount}, (_, i) =>
    buildActivityWeekHtml(countByDate, i - weekCount + 1)
  );
  const legendCells = [0, ...ACTIVITY_LEVEL_STARTS].map(
    count =>
      `<span class="activity-cell activity-${getActivityLevel(count)}"></span>`
  );
  return `
    <div class="activity-scroll">
      <div class="activity-grid" role="img" aria-label="제출 달력. ${summary}">
        <span></span>${weekdayLabels.join('')}${weeks.join('')}
      </div>
    </div>
    <div class="activity-foot">
      <span class="activity-caption" data-default="${summary}">${summary}</span>
      <span class="activity-legend" aria-hidden="true">적음 ${legendCells.join('')} 많음</span>
    </div>`;
}

/** 달력 칸에 올리면 아래 설명 줄이 그날의 제출 수로 바뀐다. 그린 뒤에 부른다. */
function bindActivityCaption(container) {
  const grid = container.querySelector('.activity-grid');
  const caption = container.querySelector('.activity-caption');
  grid.addEventListener('pointerover', event => {
    caption.textContent =
      event.target.dataset.caption || caption.dataset.default;
  });
  grid.addEventListener('pointerleave', () => {
    caption.textContent = caption.dataset.default;
  });
  // 칸이 좁으면 달력이 가로로 넘친다 — 최근 주가 보이게 오른쪽 끝에서 시작한다.
  const scroller = container.querySelector('.activity-scroll');
  scroller.scrollLeft = scroller.scrollWidth;
}
