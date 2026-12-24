// 통계 화면의 Chart.js 그래프가 함께 쓰는 것 — 토큰에서 읽는 색과 글꼴, 그리기와 지우기, 테마 전환 때 다시 칠하기.

// canvas id → {chart, buildConfig}. 같은 canvas 에 두 번 만들면 Chart.js 가 "Canvas is already in use" 로 던진다.
const drawnCharts = new Map();

function readChartStyle() {
  const root = document.documentElement;
  const readCssVariable = name =>
    getComputedStyle(root).getPropertyValue(name).trim();
  return {
    gridColor: readCssVariable('--line'),
    textColor: readCssVariable('--fg-muted'),
    lineColor: readCssVariable('--chart-line'),
    font: {
      family: readCssVariable('--font-ui'),
      size: readCssPixels(root, '--fs-label'),
    },
    lineWidthPixels: readCssPixels(root, '--bw-2'),
    pointRadiusPixels: readCssPixels(root, '--chart-point'),
    pointHoverRadiusPixels: readCssPixels(root, '--chart-point-hover'),
    barRadiusPixels: readCssPixels(root, '--r-xs'),
  };
}

/** 토큰의 색(hex)에 투명도를 붙인다. canvas 는 color-mix 를 읽지 못하는 브라우저가 있다. */
function convertHexToRgba(hex, alpha) {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return hex;
  const color = parseInt(match[1], 16);
  return `rgba(${(color >> 16) & 255}, ${(color >> 8) & 255}, ${color & 255}, ${alpha})`;
}

/** 그래프가 하나의 계열만 그려 범례는 카드 제목이 대신한다. formatLabel 은 짚은 점의 설명을 만드는 함수다. */
function buildChartOptions(style, scales, formatLabel) {
  const ticks = {color: style.textColor, font: style.font, maxRotation: 0};
  return {
    responsive: true,
    maintainAspectRatio: false,
    // 화면 밖의 그래프는 브라우저가 애니메이션을 늦춰, 내려가 보면 덜 그려져 있다.
    animation: false,
    interaction: {mode: 'index', intersect: false},
    plugins: {
      legend: {display: false},
      tooltip: {
        displayColors: false,
        titleFont: style.font,
        bodyFont: style.font,
        callbacks: {label: formatLabel},
      },
    },
    scales: {
      x: {
        ...scales.x,
        ticks: {...ticks, ...scales.x.ticks},
        grid: {display: false},
        border: {color: style.gridColor},
      },
      y: {
        ...scales.y,
        ticks: {...ticks, ...scales.y.ticks},
        grid: {color: style.gridColor},
        border: {display: false},
      },
    },
  };
}

/** buildConfig(style) 가 돌려주는 설정으로 그린다. 테마를 바꾸면 새 색으로 다시 부른다. */
function drawChart(canvasId, buildConfig) {
  destroyChart(canvasId);
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  if (typeof Chart === 'undefined') {
    canvas.replaceWith('그래프 도구를 불러오지 못했습니다. 새로고침해 주세요.');
    return;
  }
  drawnCharts.set(canvasId, {
    chart: new Chart(canvas, buildConfig(readChartStyle())),
    buildConfig,
  });
}

function destroyChart(canvasId) {
  drawnCharts.get(canvasId)?.chart.destroy();
  drawnCharts.delete(canvasId);
}

// 새로 만들지 않고 설정만 갈아 끼운다 — 화면이 숨어 있을 때 만들면 canvas 크기를 0 으로 잰다.
new MutationObserver(() => {
  const style = readChartStyle();
  for (const {chart, buildConfig} of drawnCharts.values()) {
    const {data, options} = buildConfig(style);
    chart.data = data;
    chart.options = options;
    chart.update('none');
  }
}).observe(document.documentElement, {
  attributes: true,
  attributeFilter: ['data-theme'],
});
