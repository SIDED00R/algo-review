// 언어별 풀이 — 리뷰한 문제를 다른 언어로 직접 다시 푼 풀이를 언어마다 하나씩 저장한다(`/api/language-solutions`).
// 리뷰 기록 창의 '언어별 풀이' 칸과, 문제 뷰어를 한 언어로 고정해 여는 언어별 풀이 모드를 맡는다.

function getRunLanguageLabel(value) {
  return (
    APPLICATION_METADATA.run_languages.find(
      language => language.value === value
    )?.label || value
  );
}

function isSqlRunLanguage(value) {
  return APPLICATION_METADATA.run_languages.some(
    language => language.value === value && language.sql_only
  );
}

function buildLanguageSolutionsUrl(platform, reference) {
  return `/api/language-solutions/${encodeURIComponent(platform)}/${encodeURIComponent(reference)}`;
}

function fetchLanguageSolutions(platform, reference) {
  return fetchJsonOk(
    buildLanguageSolutionsUrl(platform, reference),
    undefined,
    '언어별 풀이 조회 실패'
  );
}

function pushLanguageSolution(platform, reference, language) {
  return fetchJsonOk(
    `${buildLanguageSolutionsUrl(platform, reference)}/${encodeURIComponent(language)}/push`,
    {method: 'POST'},
    '저장소에 올리기 실패'
  );
}

// ── 리뷰 기록 창 ──

function buildLanguageSolutionRowsHtml(solutions) {
  return solutions
    .map(solution => {
      const language = escapeHtml(solution.language);
      return `
      <div class="ledger-row">
        <span class="ledger-seq">${escapeHtml(getRunLanguageLabel(solution.language))}</span>
        <span>${escapeHtml(formatLocalMonthDayTime(solution.updated_at))} 저장</span>
        <span class="language-solution-actions">
          <button type="button" class="btn-ghost" data-solution-action="view" aria-expanded="false">코드 보기</button>
          <button type="button" class="btn-secondary btn-sm" data-solution-action="continue"
            data-language="${language}">이어서 풀기</button>
          <button type="button" class="btn-secondary btn-sm" data-solution-action="push" data-language="${language}"
            data-label="저장소에 올리기" data-loading-label="올리는 중...">저장소에 올리기</button>
        </span>
      </div>
      <pre class="code-block hidden">${escapeHtml(solution.code)}</pre>`;
    })
    .join('');
}

function buildLanguageSolutionsHtml(data) {
  const originalHtml = data.original_language
    ? `원래 풀이 ${escapeHtml(data.original_language)} · `
    : '';
  const rowsHtml = data.solutions.length
    ? `<div class="ledger">${buildLanguageSolutionRowsHtml(data.solutions)}</div>`
    : '';
  return `
      <div class="field-head">
        <span class="label">언어별 풀이</span>
        <span class="hint">${originalHtml}같은 문제를 다른 언어로 다시 푼 기록 (언어당 최신 1개)</span>
      </div>
      ${rowsHtml}
      <div class="toolbar">
        <select class="select filter-fixed" data-options="exec-languages" aria-label="다시 풀 언어"></select>
        <button type="button" class="btn-primary btn-sm" data-solution-action="start">이 언어로 풀기</button>
        <span class="action-msg" aria-live="polite"></span>
      </div>`;
}

// 원래 풀이 언어는 고를 수 없다 — 저장소에서 리뷰한 코드와 같은 파일이 된다.
function fillSolutionLanguageChoices(select, originalRunLanguage) {
  fillDataOptions(select.parentElement);
  for (const option of select.options)
    option.hidden = option.value === originalRunLanguage;
  if (select.selectedOptions[0]?.hidden)
    select.value =
      [...select.options].find(option => !option.hidden)?.value ?? '';
}

function toggleSolutionCode(button) {
  const codeBlock = button.closest('.ledger-row').nextElementSibling;
  const isOpen = !codeBlock.classList.toggle('hidden');
  button.textContent = isOpen ? '코드 닫기' : '코드 보기';
  button.setAttribute('aria-expanded', String(isOpen));
}

// 리뷰 기록 창의 포커스 복원(마이크로태스크)이 끝난 뒤에 뷰어를 연다 — 같은 틱에 열면 그 복원이
// 포커스를 뷰어 뒤의 목록 행으로 가져간다.
function openSolutionViewer(review, language) {
  closeReviewModal();
  queueMicrotask(() =>
    openProblemModal(
      review.platform,
      review.problem_reference,
      review.title,
      review.tier_name,
      {solutionLanguage: language}
    )
  );
}

async function pushSolutionFromReviewModal(container, review, button) {
  const messageElement = container.querySelector('.action-msg');
  // 같은 저장소에 커밋이 겹치면 늦은 쪽이 거절된다 — 올리는 동안 다른 언어의 올리기도 막는다.
  const pushButtons = container.querySelectorAll(
    '[data-solution-action="push"]'
  );
  setLoading(button, true);
  for (const pushButton of pushButtons) pushButton.disabled = true;
  messageElement.textContent = '';
  messageElement.className = 'action-msg';
  try {
    const data = await pushLanguageSolution(
      review.platform,
      review.problem_reference,
      button.dataset.language
    );
    messageElement.textContent = `저장소에 올렸습니다 — ${data.path}`;
    messageElement.classList.add('ok');
  } catch (e) {
    messageElement.textContent = e.message;
    messageElement.classList.add('bad');
  } finally {
    setLoading(button, false);
    for (const pushButton of pushButtons) pushButton.disabled = false;
  }
}

function handleLanguageSolutionsClick(event, container, review) {
  const button = event.target.closest('[data-solution-action]');
  if (!button) return;
  const action = button.dataset.solutionAction;
  if (action === 'view') {
    toggleSolutionCode(button);
  } else if (action === 'push') {
    pushSolutionFromReviewModal(container, review, button);
  } else {
    const language =
      action === 'start'
        ? container.querySelector('select').value
        : button.dataset.language;
    if (language) openSolutionViewer(review, language);
  }
}

/**
 * 리뷰 기록 창의 '언어별 풀이' 칸을 그린다. 조회 실패는 이 칸에만 보인다.
 * @param {HTMLElement} container  칸 자리(빈 div)
 * @param {object} review  문제의 최신 회차
 * @param {function(): boolean} isCurrent  그 사이 창이 닫히거나 다른 문제로 바뀌었으면 false
 */
async function renderLanguageSolutionsBox(container, review, isCurrent) {
  let data;
  try {
    data = await fetchLanguageSolutions(
      review.platform,
      review.problem_reference
    );
  } catch (e) {
    if (!isCurrent()) return;
    container.className = 'language-solutions';
    container.innerHTML = `<div class="alert alert-error">언어별 풀이를 불러오지 못했습니다 — ${escapeHtml(e.message)}</div>`;
    return;
  }
  // SQL 문제는 다른 언어로 다시 풀 수 없다.
  if (!isCurrent() || isSqlRunLanguage(data.original_run_language)) return;
  container.className = 'language-solutions';
  container.innerHTML = buildLanguageSolutionsHtml(data);
  fillSolutionLanguageChoices(
    container.querySelector('select'),
    data.original_run_language
  );
  container.addEventListener('click', event =>
    handleLanguageSolutionsClick(event, container, review)
  );
}

// ── 문제 뷰어의 언어별 풀이 모드 ──
// 언어 선택을 그 언어로 고정하고 임시 저장 자리를 언어마다 나눈다(키는 problem-modal.js 가 만든다).
// 일반 모드면 null 이다. data 는 조회한 언어별 풀이 응답이고, 조회 전이거나 실패했으면 null 이다.
let viewerSolutionMode = null;
// 모드에 들어오기 직전의 언어 선택 — 일반 모드로 돌아갈 때 되돌린다.
let languageBeforeSolutionMode = '';

function getViewerSolutionLanguage() {
  return viewerSolutionMode?.language || null;
}

function setSolutionStatus(text, isError = false) {
  const status = document.getElementById('pm-solution-status');
  status.textContent = text;
  status.classList.toggle('hint-bad', isError);
}

function showSavedSolutionStatus(language, updatedAt) {
  setSolutionStatus(
    `${getRunLanguageLabel(language)} 풀이 저장됨 · ${formatLocalMonthDayTime(updatedAt)}`
  );
}

function setViewerSolutionUiVisible(visible) {
  for (const id of [
    'pm-solution-mode',
    'pm-solution-save-btn',
    'pm-solution-push-btn',
    'pm-solution-status',
  ])
    document.getElementById(id).classList.toggle('hidden', !visible);
  // 이 모드의 주 동작은 풀이 저장이다 — 리뷰 진행은 보조 버튼으로 내린다.
  const reviewButton = document.getElementById('pm-review-btn');
  reviewButton.classList.toggle('btn-primary', !visible);
  reviewButton.classList.toggle('btn-secondary', visible);
  // 앞 모드에서 끝나지 않은 저장·올리기의 진행 중 표시를 지운다.
  setLoading(document.getElementById('pm-solution-save-btn'), false);
  setLoading(document.getElementById('pm-solution-push-btn'), false);
}

function setViewerLanguage(language, locked) {
  const select = document.getElementById('pm-language');
  if (language) select.value = language;
  select.disabled = locked;
  // 프로그램으로 바꾼 값은 change 를 내지 않는다 — 에디터 모드 전환이 그 이벤트에 걸려 있다.
  select.dispatchEvent(new Event('change'));
}

function findSavedSolution(mode) {
  return mode.data?.solutions.find(
    solution => solution.language === mode.language
  );
}

function renderViewerSolutionChips(mode) {
  const chips = [];
  if (mode.data.original_language) {
    const original = document.createElement('span');
    original.className = 'tag';
    original.textContent = `${mode.data.original_language} (원래 풀이)`;
    chips.push(original);
  }
  for (const solution of mode.data.solutions) {
    const isCurrent = solution.language === mode.language;
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = isCurrent ? 'btn-toggle active' : 'btn-toggle';
    chip.setAttribute('aria-pressed', String(isCurrent));
    chip.dataset.language = solution.language;
    chip.textContent = getRunLanguageLabel(solution.language);
    chips.push(chip);
  }
  document.getElementById('pm-solution-chips').replaceChildren(...chips);
}

async function loadViewerSolutions(mode) {
  try {
    const data = await fetchLanguageSolutions(
      mode.problem.platform,
      mode.problem.reference
    );
    if (viewerSolutionMode !== mode) return;
    mode.data = data;
    renderViewerSolutionChips(mode);
    const saved = findSavedSolution(mode);
    if (saved) showSavedSolutionStatus(mode.language, saved.updated_at);
  } catch (e) {
    if (viewerSolutionMode !== mode) return;
    setSolutionStatus(`저장된 풀이를 불러오지 못했습니다 — ${e.message}`, true);
  }
}

/**
 * 문제 뷰어를 열 때 부른다. language 가 있으면 그 언어로 고정하고 저장된 풀이를 조회하고,
 * 없으면 일반 모드로 돌아간다. 조회가 끝나면(실패해도) resolve 된다.
 */
function startViewerSolutionMode(problem, tierName, language) {
  if (!language) {
    stopViewerSolutionMode();
    return Promise.resolve();
  }
  if (!viewerSolutionMode)
    languageBeforeSolutionMode = document.getElementById('pm-language').value;
  const mode = {problem, tierName, language, data: null};
  viewerSolutionMode = mode;
  setViewerLanguage(language, true);
  document.getElementById('pm-solution-hint').textContent =
    `${getRunLanguageLabel(language)} 로 다시 푸는 중 (언어 고정) · 저장된 풀이:`;
  document.getElementById('pm-solution-chips').replaceChildren();
  setSolutionStatus('');
  setViewerSolutionUiVisible(true);
  return loadViewerSolutions(mode);
}

/** 일반 모드로 돌아간다 — 언어 고정을 풀고 모드에 들어오기 전 언어로 되돌린다. 뷰어를 닫을 때도 부른다. */
function stopViewerSolutionMode() {
  if (!viewerSolutionMode) return;
  viewerSolutionMode = null;
  setViewerLanguage(languageBeforeSolutionMode, false);
  setViewerSolutionUiVisible(false);
}

/** 임시 저장본이 없어 에디터가 비었으면 저장된 풀이를 채운다. 손대지 않은 채로는 임시 저장하지 않는다. */
function fillSavedSolution(problem) {
  const mode = viewerSolutionMode;
  if (mode?.problem !== problem || window.getEditorValue('pm-code').trim())
    return;
  const saved = findSavedSolution(mode);
  if (!saved) return;
  window.setEditorValue('pm-code', saved.code);
  // setEditorValue 는 들여쓰기를 바꾸므로 기준은 에디터에서 다시 읽는다.
  window.setDraftBlank('pm-code', window.getEditorValue('pm-code'));
}

function recordSavedSolution(mode, code, updatedAt) {
  if (!mode.data) return;
  const others = mode.data.solutions.filter(
    solution => solution.language !== mode.language
  );
  mode.data.solutions = [
    {language: mode.language, code, updated_at: updatedAt},
    ...others,
  ];
  renderViewerSolutionChips(mode);
}

/**
 * 에디터의 코드를 이 언어의 풀이로 저장하고 응답을 돌려준다. 저장하지 못했거나 저장 중에 모드가
 * 바뀌었으면(서버에는 저장됐어도) null 이다.
 */
async function saveViewerSolution() {
  const mode = viewerSolutionMode;
  if (!mode) return null;
  const code = window.getEditorValue('pm-code');
  if (!code.trim()) {
    setSolutionStatus('저장할 코드가 없습니다.', true);
    return null;
  }
  const button = document.getElementById('pm-solution-save-btn');
  const pushButton = document.getElementById('pm-solution-push-btn');
  // 저장과 올리기는 서로를 막는다 — 겹치면 올라간 코드와 화면 문구가 어긋난다. 올리기 안에서 불렸으면 그쪽이 푼다.
  const pushWasLocked = pushButton.disabled;
  setLoading(button, true);
  pushButton.disabled = true;
  try {
    const data = await fetchJsonOk(
      buildLanguageSolutionsUrl(mode.problem.platform, mode.problem.reference),
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({language: mode.language, code}),
      },
      '풀이 저장 실패'
    );
    if (viewerSolutionMode !== mode) return null;
    // 저장한 코드는 손대지 않은 내용으로 본다 — 남은 작업본은 다음 자동 저장(닫을 때 포함)에서 지워진다.
    window.setDraftBlank('pm-code', code);
    recordSavedSolution(mode, code, data.updated_at);
    showSavedSolutionStatus(mode.language, data.updated_at);
    return data;
  } catch (e) {
    if (viewerSolutionMode === mode)
      setSolutionStatus(`풀이 저장 실패 — ${e.message}`, true);
    return null;
  } finally {
    if (viewerSolutionMode === mode) {
      setLoading(button, false);
      if (!pushWasLocked) pushButton.disabled = false;
    }
  }
}

// 화면의 코드를 먼저 저장하고 올린다 — 서버는 저장된 풀이를 올린다.
async function pushViewerSolution() {
  const mode = viewerSolutionMode;
  if (!mode) return;
  const button = document.getElementById('pm-solution-push-btn');
  const saveButton = document.getElementById('pm-solution-save-btn');
  setLoading(button, true);
  try {
    if (!(await saveViewerSolution())) return;
    saveButton.disabled = true;
    const data = await pushLanguageSolution(
      mode.problem.platform,
      mode.problem.reference,
      mode.language
    );
    if (viewerSolutionMode === mode)
      setSolutionStatus(`저장소에 올렸습니다 — ${data.path}`);
  } catch (e) {
    if (viewerSolutionMode === mode)
      setSolutionStatus(`저장소에 올리기 실패 — ${e.message}`, true);
  } finally {
    if (viewerSolutionMode === mode) {
      setLoading(button, false);
      saveButton.disabled = false;
    }
  }
}

// 다른 언어 칩은 그 언어 모드로 다시 연다. 닫기가 대기 중인 임시 저장을 먼저 보낸다.
document
  .getElementById('pm-solution-chips')
  .addEventListener('click', event => {
    const language = event.target.closest('button[data-language]')?.dataset
      .language;
    const mode = viewerSolutionMode;
    if (!mode || !language || language === mode.language) return;
    closeProblemModal();
    openProblemModal(
      mode.problem.platform,
      mode.problem.reference,
      mode.problem.title,
      mode.tierName,
      {solutionLanguage: language}
    );
    // 누른 칩이 다시 그려지며 사라졌다 — 포커스를 뷰어 안으로 되돌린다.
    recoverModalFocus(document.getElementById('problem-modal'));
  });
document
  .getElementById('pm-solution-save-btn')
  .addEventListener('click', saveViewerSolution);
document
  .getElementById('pm-solution-push-btn')
  .addEventListener('click', pushViewerSolution);
