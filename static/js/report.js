// 종합 리포트 탭 — 리포트를 만들어 저장하고, 저장된 것을 날짜로 골라 보거나 둘을 나란히 비교한다.
const reportButton = document.getElementById('report-btn');
reportButton.dataset.label = '리포트 생성';
reportButton.dataset.loadingLabel = '리포트 생성 중...';
const reportStatus = document.getElementById('report-status');
const reportSelect = document.getElementById('report-select');
const reportCompareSelect = document.getElementById('report-compare');

// 요청 세대 토큰 — 플랫폼을 바꾸면 늦게 온 이전 플랫폼 응답이 새 목록을 덮는다.
let reportToken = 0;
let selectedReportPlatform = APPLICATION_METADATA.default_statistics_platform;
// 고른 플랫폼의 저장된 리포트, 최근 것부터.
let reports = [];

/** 저장된 리포트를 불러와 최근 것을 보인다. */
async function loadReports() {
  // 만드는 중이면 그 결과가 목록을 새로 그린다 — 여기서 세대를 올리면 결과가 버려진다.
  if (reportButton.disabled) return;
  const token = ++reportToken;
  reportStatus.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 저장된 리포트를 불러오는 중...</div>';
  try {
    const data = await fetchJsonOk(
      `/api/reports?platform=${selectedReportPlatform}`,
      undefined,
      '리포트 목록을 불러오지 못했습니다.'
    );
    if (token !== reportToken) return;
    showReports(data.reports);
  } catch (e) {
    if (token !== reportToken) return;
    showError(reportStatus, e.message);
  }
}

async function createReport() {
  const token = ++reportToken;
  setLoading(reportButton, true);
  reportStatus.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 종합 분석 중입니다... (10~20초 소요)</div>';
  try {
    const report = await fetchJsonOk(
      `/api/reports?platform=${selectedReportPlatform}`,
      {method: 'POST'},
      '리포트 생성 실패'
    );
    if (token !== reportToken) return;
    showReports([report, ...reports]);
  } catch (e) {
    if (token !== reportToken) return;
    showError(reportStatus, e.message);
  } finally {
    if (token === reportToken) setLoading(reportButton, false);
  }
}

function formatReportTime(report) {
  return formatLocalDateTime(report.created_at);
}

/** 목록을 바꾸고 가장 최근 리포트를 고른 상태로 그린다. */
function showReports(nextReports) {
  reports = nextReports;
  document
    .getElementById('report-picker')
    .classList.toggle('hidden', reports.length === 0);
  reportStatus.innerHTML = reports.length
    ? ''
    : '<div class="alert alert-info">저장된 리포트가 없습니다. \'리포트 생성\'을 눌러 첫 리포트를 만드세요.</div>';
  fillSelect(
    reportSelect,
    reports.map(report => ({value: report.id, label: formatReportTime(report)}))
  );
  renderCompareChoices();
  renderSelectedReports();
}

function renderCompareChoices() {
  const others = reports.filter(
    report => String(report.id) !== reportSelect.value
  );
  fillSelect(
    reportCompareSelect,
    [{value: '', label: '비교 안 함'}].concat(
      others.map(report => ({
        value: report.id,
        label: formatReportTime(report),
      }))
    ),
    reportCompareSelect.value
  );
  reportCompareSelect.disabled = others.length === 0;
}

function buildReportCardHtml(report) {
  const tagButtonsHtml = report.weak_tags
    .map(
      weakTag =>
        `<button type="button" class="btn-secondary btn-sm" data-search-tag="${escapeHtml(weakTag.search_tag)}">${escapeHtml(weakTag.tag)}</button>`
    )
    .join('');
  return `
      <div class="result-card">
        <div class="field-head">
          <h3 class="section-title section-title-flush">${escapeHtml(formatReportTime(report))}</h3>
          <button type="button" class="btn-ghost push-right" data-delete-report="${report.id}">지우기</button>
        </div>
        ${
          tagButtonsHtml
            ? `<div class="action-row"><span class="hint">약한 분야에서 추천받기</span>${tagButtonsHtml}</div>`
            : ''
        }
        <div class="feedback-box"><div class="markdown-body">${renderMarkdown(report.content)}</div></div>
      </div>`;
}

function renderSelectedReports() {
  const selectedIds = [reportSelect.value, reportCompareSelect.value];
  // 목록은 최근 것부터다 — 비교할 때는 지난 것을 왼쪽에 둔다.
  const selected = reports
    .filter(report => selectedIds.includes(String(report.id)))
    .reverse();
  const isComparing = selected.length > 1;
  const tab = document.getElementById('tab-report');
  tab.classList.toggle('measure-list', isComparing);
  tab.classList.toggle('measure-prose', !isComparing);
  const result = document.getElementById('report-result');
  result.classList.toggle('report-columns', isComparing);
  result.innerHTML = selected.map(buildReportCardHtml).join('');
  result.querySelectorAll('[data-delete-report]').forEach(button => {
    button.addEventListener('click', () => deleteReport(button));
  });
  result.querySelectorAll('[data-search-tag]').forEach(button => {
    button.addEventListener('click', () =>
      openRecommendTab(selectedReportPlatform, button.dataset.searchTag)
    );
  });
}

async function deleteReport(button) {
  if (!confirm('이 리포트를 지울까요? 되돌릴 수 없습니다.')) return;
  const id = button.dataset.deleteReport;
  button.disabled = true;
  try {
    await fetchJsonOk(
      `/api/reports/${id}`,
      {method: 'DELETE'},
      '리포트를 지우지 못했습니다.'
    );
    showReports(reports.filter(report => String(report.id) !== id));
  } catch (e) {
    button.disabled = false;
    alert(e.message);
  }
}

document.querySelectorAll('[data-report-platform]').forEach(button => {
  button.addEventListener('click', () => {
    if (button.dataset.reportPlatform === selectedReportPlatform) return;
    selectedReportPlatform = button.dataset.reportPlatform;
    document
      .querySelectorAll('[data-report-platform]')
      .forEach(toggleButton => {
        const isActive = toggleButton === button;
        toggleButton.classList.toggle('active', isActive);
        toggleButton.setAttribute('aria-pressed', String(isActive));
      });
    // 만드는 중이던 이전 플랫폼 리포트는 서버가 저장한다 — 화면에서는 버튼만 되돌리고 새 목록을 읽는다.
    setLoading(reportButton, false);
    showReports([]);
    loadReports();
  });
});

reportButton.addEventListener('click', createReport);
reportSelect.addEventListener('change', () => {
  renderCompareChoices();
  renderSelectedReports();
});
reportCompareSelect.addEventListener('change', renderSelectedReports);
