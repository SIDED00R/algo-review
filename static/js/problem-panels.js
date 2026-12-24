// 문제 풀이 창의 왼쪽 탭 — 문제, 힌트, 질문, 메모, 지난 제출.
const viewerPanelTabs = [
  ...document.querySelectorAll('#pm-tabs [data-pm-panel]'),
];
const STATEMENT_PANEL = 'pm-statement-panel';
// 문제 본문을 함께 보내야 답할 수 있는 탭 — 본문이 오기 전에는 누를 수 없다.
const STATEMENT_BOUND_PANELS = ['pm-hints', 'pm-ask'];

// 탭이 속한 문제(problem-modal.js 의 currentProblem 객체). 늦게 온 이전 문제의 기록을 버리는 데 쓴다.
let panelProblem = null;

function showViewerPanel(name) {
  viewerPanelTabs.forEach(tab => {
    document
      .getElementById(tab.dataset.pmPanel)
      .classList.toggle('hidden', tab.dataset.pmPanel !== name);
  });
  markActiveButton(
    viewerPanelTabs,
    viewerPanelTabs.find(tab => tab.dataset.pmPanel === name)
  );
}

function setStatementPanelsLocked(isLocked) {
  viewerPanelTabs
    .filter(tab => STATEMENT_BOUND_PANELS.includes(tab.dataset.pmPanel))
    .forEach(tab => {
      tab.disabled = isLocked;
    });
}

/** openProblemModal 이 문제를 열 때 부른다. 앞 문제의 저장하지 않은 메모를 저장하고 새 문제의 기록을 읽는다. */
function resetProblemPanels(problem) {
  const noteSaved = flushProblemNote();
  panelProblem = problem;
  showViewerPanel(STATEMENT_PANEL);
  setStatementPanelsLocked(true);
  document.getElementById('pm-past-count').textContent = '';
  loadProblemRecord(problem, noteSaved);
}

/** 풀이 창이 열려 있으면 그 문제의 메모와 지난 제출을 다시 읽는다. 기록 창에서 바꾼 뒤에 부른다. */
function refreshProblemPanels() {
  const viewer = document.getElementById('problem-modal');
  if (panelProblem && !viewer.classList.contains('hidden')) {
    loadProblemRecord(panelProblem);
  }
}

/** 본문을 그린 뒤 부른다. */
function unlockStatementPanels() {
  setStatementPanelsLocked(false);
}

/** 그 문제의 메모·즐겨찾기와 지난 제출을 읽어 두 탭을 채운다. noteSaved 는 먼저 끝나야 하는 메모 저장이다. */
async function loadProblemRecord(problem, noteSaved = null) {
  const noteContainer = document.getElementById('pm-note');
  const pastContainer = document.getElementById('pm-past');
  noteContainer.innerHTML = '<p class="hint">불러오는 중...</p>';
  pastContainer.innerHTML = noteContainer.innerHTML;
  await noteSaved;
  let data;
  try {
    data = await fetchJsonOk(
      buildProblemUrl(
        '/api/reviews/problem',
        problem.platform,
        problem.reference
      ),
      undefined,
      '지난 기록을 불러오지 못했습니다.'
    );
  } catch (e) {
    if (panelProblem !== problem) return;
    showErrorIn(noteContainer, e.message);
    showErrorIn(pastContainer, e.message);
    return;
  }
  if (panelProblem !== problem) return;
  noteContainer.innerHTML = `${buildNoteHtml(data.mark.note)}${buildFavoriteButtonHtml()}`;
  bindProblemMark(
    noteContainer,
    problem.platform,
    problem.reference,
    data.mark
  );
  renderPastSubmissions(pastContainer, problem, data.reviews);
}

/** 숨은 탭에 오류를 넣는다. showError 는 컨테이너를 보이게 해 고르지 않은 탭이 함께 뜬다. */
function showErrorIn(container, message) {
  container.innerHTML = `<div class="alert alert-error">${escapeHtml(message)}</div>`;
}

/** 지난 제출 목록. 누르면 그 회차의 리뷰를 연다. reviews 는 최신 회차가 앞이다. */
function renderPastSubmissions(container, problem, reviews) {
  document.getElementById('pm-past-count').textContent = reviews.length
    ? ` ${reviews.length}`
    : '';
  if (!reviews.length) {
    container.innerHTML =
      '<p class="empty-note">아직 이 문제를 제출한 기록이 없습니다.</p>';
    return;
  }
  container.innerHTML = `<div class="ledger">${reviews
    .map(
      (review, i) => `
      <button type="button" class="ledger-row is-clickable">
        <span class="ledger-sequence">${reviews.length - i}차</span>
        <span>${escapeHtml(formatLocalDate(review.created_at))}</span>
        <span class="ledger-meta">${escapeHtml([review.language, review.complexity].filter(Boolean).join(', '))}</span>
        ${buildEfficiencyHtml(review.efficiency)}
      </button>`
    )
    .join('')}</div>`;
  container.querySelectorAll('.ledger-row').forEach((row, i) => {
    row.addEventListener('click', () =>
      openReviewModal(problem.platform, problem.reference, i)
    );
  });
}

viewerPanelTabs.forEach(tab => {
  tab.addEventListener('click', () => showViewerPanel(tab.dataset.pmPanel));
});
