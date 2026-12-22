// 문제 뷰어의 단계별 힌트 — 버튼을 누를 때마다 다음 단계 하나를 받는다. 받은 힌트는 서버가 저장해 다시 열어도 그대로 보인다.
const hintSection = document.getElementById('pm-hints');
const hintList = document.getElementById('pm-hint-list');
const hintButton = document.getElementById('pm-hint-btn');
const hintMessage = document.getElementById('pm-hint-msg');

// 힌트가 속한 문제(problem-modal.js 의 currentProblem 객체)와 받은 단계 수.
let hintProblem = null;
let receivedHintCount = 0;

/** openProblemModal 이 문제를 열 때 부른다. 본문이 뜨기 전에는 숨긴다. */
function resetProblemHints(problem) {
  hintProblem = problem;
  receivedHintCount = 0;
  hintSection.classList.add('hidden');
  hintList.innerHTML = '';
  hintMessage.textContent = '';
}

/** 본문을 그린 뒤 부른다. 전에 받은 힌트가 있으면 접어서 보인다. */
async function showProblemHints() {
  const problem = hintProblem;
  hintButton.disabled = true;
  hintSection.classList.remove('hidden');
  renderHintButton();
  try {
    const {hints} = await fetchJsonOk(
      buildProblemUrl(
        '/api/problem/hints',
        problem.platform,
        problem.reference
      ),
      undefined,
      '받은 힌트를 불러오지 못했습니다.'
    );
    if (hintProblem !== problem) return;
    hints.forEach(hint => appendHint(hint, false));
    hintButton.disabled = false;
  } catch (e) {
    if (hintProblem !== problem) return;
    hintMessage.textContent = e.message;
  }
}

function renderHintButton() {
  const nextStep = APPLICATION_METADATA.hint_steps[receivedHintCount];
  hintButton.classList.toggle('hidden', !nextStep);
  if (!nextStep) return;
  hintButton.dataset.label = `${receivedHintCount + 1}단계 힌트 보기 — ${nextStep}`;
  hintButton.dataset.loadingLabel = '힌트를 만드는 중...';
  hintButton.textContent = hintButton.dataset.label;
}

function appendHint(hint, isOpen) {
  const details = document.createElement('details');
  details.className = 'pm-hint';
  details.open = isOpen;
  details.innerHTML = `
    <summary>
      <span class="toggle-arrow"><svg aria-hidden="true"><use href="#i-chevron" /></svg></span>
      ${hint.step}단계 — ${escapeHtml(APPLICATION_METADATA.hint_steps[hint.step - 1])}
    </summary>
    <div class="markdown-body">${renderMarkdown(hint.content)}</div>`;
  renderTextMath(details);
  hintList.appendChild(details);
  receivedHintCount = hint.step;
  renderHintButton();
}

async function revealNextHint() {
  const problem = hintProblem;
  hintMessage.textContent = '';
  setLoading(hintButton, true);
  try {
    const hint = await postJson(
      '/api/problem/hints',
      {
        platform: problem.platform,
        problem_reference: problem.reference,
        title: problem.title || '',
        statement: buildProblemContextText(problem),
        step: receivedHintCount + 1,
      },
      '힌트를 받지 못했습니다.'
    );
    if (hintProblem !== problem) return;
    setLoading(hintButton, false);
    appendHint(hint, true);
  } catch (e) {
    if (hintProblem !== problem) return;
    setLoading(hintButton, false);
    hintMessage.textContent = e.message;
  }
}

hintButton.addEventListener('click', revealNextHint);
