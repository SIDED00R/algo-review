// 리포트 탭 — 리포트를 만들어 저장하고, 왼쪽 목록에서 골라 읽거나 둘을 나란히 비교한다.
const reportButton = document.getElementById('report-btn');
const reportStatus = document.getElementById('report-status');
const reportList = document.getElementById('report-list');
const reportCompareSelect = document.getElementById('report-compare');
const reportPlatformButtons = [
  ...document.querySelectorAll('[data-report-platform]'),
];

// 요청 세대 토큰 — 플랫폼을 바꾸면 늦게 온 이전 플랫폼 응답이 새 목록을 덮는다.
let reportToken = 0;
let selectedReportPlatform = APPLICATION_METADATA.default_statistics_platform;
// 고른 플랫폼의 저장된 리포트, 최근 것부터.
let reports = [];
let selectedReportId = '';
// 리포트를 만드는 중인 플랫폼. 플랫폼을 바꿨다 돌아왔을 때 같은 리포트를 또 만들지 못하게 한다.
const creatingReportPlatforms = new Set();

function showReportStatus(html) {
  reportStatus.classList.toggle('hidden', !html);
  reportStatus.innerHTML = html;
}

/** 저장된 리포트를 불러와 최근 것을 보인다. */
async function loadReports() {
  const token = ++reportToken;
  showReportStatus(
    '<div class="empty-note"><span class="spinner"></span> 불러오는 중...</div>'
  );
  let data;
  try {
    data = await fetchJsonOk(
      `/api/reports?platform=${selectedReportPlatform}`,
      undefined,
      '리포트를 불러오지 못했습니다.'
    );
  } catch (e) {
    if (token !== reportToken) return;
    showError(reportStatus, e.message);
    return;
  }
  if (token !== reportToken) return;
  showReports(data.reports);
}

async function createReport() {
  const platform = selectedReportPlatform;
  creatingReportPlatforms.add(platform);
  setLoading(reportButton, true);
  renderReportStatus();
  let errorMessage = '';
  try {
    await fetchJsonOk(
      `/api/reports?platform=${platform}`,
      {method: 'POST'},
      '리포트를 만들지 못했습니다.'
    );
  } catch (e) {
    errorMessage = e.message;
  }
  creatingReportPlatforms.delete(platform);
  // 다른 플랫폼을 보고 있으면 저장만 된다. 돌아올 때 목록을 다시 읽는다.
  if (platform !== selectedReportPlatform) return;
  setLoading(reportButton, false);
  if (errorMessage) showError(reportStatus, errorMessage);
  else loadReports();
}

function renderReportStatus() {
  if (creatingReportPlatforms.has(selectedReportPlatform)) {
    showReportStatus(
      '<div class="alert"><span class="spinner"></span> 기록을 읽고 있습니다. 10~20초 걸립니다.</div>'
    );
    return;
  }
  showReportStatus(
    reports.length
      ? ''
      : '<p class="empty-note">저장된 리포트가 없습니다. 새로 만들기를 누르면 지금까지의 풀이를 정리해 드립니다.</p>'
  );
}

/** 목록을 바꾸고 가장 최근 리포트를 고른 상태로 그린다. */
function showReports(nextReports) {
  reports = nextReports;
  selectedReportId = String(reports[0]?.id ?? '');
  reportList.classList.toggle('hidden', !reports.length);
  renderReportStatus();
  renderReportList();
  renderCompareChoices();
  renderSelectedReports();
}

function renderReportList() {
  const buttons = reports.map(report => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'report-list-item';
    button.textContent = formatLocalDateTime(report.created_at);
    button.addEventListener('click', () => {
      selectedReportId = String(report.id);
      markActiveButton(buttons, button);
      renderCompareChoices();
      renderSelectedReports();
    });
    return button;
  });
  markActiveButton(
    buttons,
    buttons[reports.findIndex(report => String(report.id) === selectedReportId)]
  );
  reportList.replaceChildren(...buttons);
}

function renderCompareChoices() {
  const others = reports.filter(
    report => String(report.id) !== selectedReportId
  );
  fillSelect(
    reportCompareSelect,
    [{value: '', label: '다른 리포트와 비교'}].concat(
      others.map(report => ({
        value: report.id,
        label: formatLocalDateTime(report.created_at),
      }))
    ),
    reportCompareSelect.value
  );
  document
    .getElementById('report-compare-box')
    .classList.toggle('hidden', !others.length);
}

function buildReportCardHtml(report) {
  const tagButtonsHtml = report.weak_tags
    .map(
      weakTag =>
        `<button type="button" class="btn-secondary btn-sm" data-search-tag="${escapeHtml(weakTag.search_tag)}">${escapeHtml(weakTag.tag)}</button>`
    )
    .join('');
  return `
      <article class="card report-card">
        <div class="card-head">
          <h2>${escapeHtml(formatLocalDate(report.created_at))} 리포트</h2>
          <button type="button" class="btn-ghost is-quiet" data-delete-report="${report.id}">지우기</button>
        </div>
        <div class="markdown-body">${renderMarkdown(report.content)}</div>
        ${
          tagButtonsHtml
            ? `<div class="action-row"><h3>약한 분야 풀어 보기</h3>${tagButtonsHtml}</div>`
            : ''
        }
      </article>`;
}

function renderSelectedReports() {
  const selectedIds = [selectedReportId, reportCompareSelect.value];
  // 목록은 최근 것부터다 — 비교할 때는 지난 것을 왼쪽에 둔다.
  const selectedReports = reports
    .filter(report => selectedIds.includes(String(report.id)))
    .reverse();
  const result = document.getElementById('report-result');
  result.className = selectedReports.length > 1 ? 'columns' : '';
  result.innerHTML = selectedReports.map(buildReportCardHtml).join('');
  renderTextMath(result);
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
  } catch (e) {
    button.disabled = false;
    alert(e.message);
    return;
  }
  showReports(reports.filter(report => String(report.id) !== id));
}

reportPlatformButtons.forEach(button => {
  button.addEventListener('click', () => {
    if (button.dataset.reportPlatform === selectedReportPlatform) return;
    selectedReportPlatform = button.dataset.reportPlatform;
    markActiveButton(reportPlatformButtons, button);
    setLoading(
      reportButton,
      creatingReportPlatforms.has(selectedReportPlatform)
    );
    showReports([]);
    loadReports();
  });
});

reportButton.dataset.label = '새로 만들기';
reportButton.dataset.loadingLabel = '만드는 중...';
reportButton.addEventListener('click', createReport);
reportCompareSelect.addEventListener('change', renderSelectedReports);
