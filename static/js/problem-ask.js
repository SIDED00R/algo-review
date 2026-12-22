// 문제 뷰어 질문 — 열린 문제의 본문과 질문(앞선 대화 포함)을 /api/problem/ask 로 보내 답을 쌓는다.
// 대화는 문제를 열 때마다 새로 시작한다. 서버는 대화를 저장하지 않아 앞선 문답을 매번 함께 보낸다.

// 서버 상한(routes/api_schemas.py 의 MAX_ASK_TURNS·MAX_ANSWER_LENGTH)과 같다.
const ASK_HISTORY_TURNS = 5;
const ASK_ANSWER_MAX_LENGTH = 20000;
const ASK_SECTION_LABELS = {
  statement: '문제',
  input: '입력',
  output: '출력',
  limit: '제한',
  note: '노트',
  hint: '힌트',
};

// 대화가 속한 문제(problem-modal.js 의 currentProblem 객체)와 그 문답 목록.
let askProblem = null;
let askTurns = [];

// openProblemModal 이 문제를 열 때 부른다. 본문이 뜨기 전에는 질문 칸을 숨긴다.
function resetProblemAsk(problem) {
  askProblem = problem;
  askTurns = [];
  document.getElementById('pm-ask').classList.add('hidden');
  document.getElementById('pm-ask-thread').innerHTML = '';
  document.getElementById('pm-ask-input').value = '';
  setLoading(document.getElementById('pm-ask-btn'), false);
}

// openProblemModal 이 본문을 그린 뒤 부른다.
function showProblemAsk() {
  document.getElementById('pm-ask').classList.remove('hidden');
}

// 뷰어가 받은 본문을 텍스트 한 덩어리로. CF·백준은 섹션 + 예제(입력·출력), LeetCode 는 텍스트판
// 하나다 — LeetCode 예제는 입력만 있고 본문에 이미 실려 있어 붙이지 않는다.
function buildProblemContextText(problem) {
  const parts = Object.entries(problem.sections || {})
    .filter(([, text]) => text)
    .map(([key, text]) => `### ${ASK_SECTION_LABELS[key] || key}\n${text}`);
  (problem.samples || []).forEach((sample, i) => {
    if (sample.output === undefined || sample.output === null) return;
    parts.push(
      `### 예제 ${i + 1}\n입력:\n${sample.input}\n출력:\n${sample.output}`
    );
  });
  return parts.join('\n\n');
}

// 질문 한 줄과 답 자리를 대화 끝에 붙이고 답 자리를 돌려준다.
function appendAskTurn(question) {
  const turnElement = document.createElement('div');
  turnElement.className = 'pm-ask-turn';
  turnElement.innerHTML = `
    <div class="pm-ask-q">${escapeHtml(question)}</div>
    <div class="pm-ask-a"><span class="spinner spinner-sm"></span> 답을 기다리는 중...</div>`;
  document.getElementById('pm-ask-thread').appendChild(turnElement);
  return turnElement.querySelector('.pm-ask-a');
}

function buildAskRequestBody(problem, question) {
  return JSON.stringify({
    platform: problem.platform,
    problem_reference: problem.reference,
    title: problem.title || '',
    statement: buildProblemContextText(problem),
    question,
    code: document.getElementById('pm-ask-with-code').checked
      ? window.getEditorValue('pm-code')
      : '',
    history: askTurns.slice(-ASK_HISTORY_TURNS).map(turn => ({
      question: turn.question,
      answer: turn.answer.slice(0, ASK_ANSWER_MAX_LENGTH),
    })),
  });
}

/** AI 가 쓴 글의 $…$ 수식을 그린다. 힌트(problem-hint.js)도 쓴다. */
function renderTextMath(element) {
  if (typeof renderMathInElement === 'undefined') return;
  renderMathInElement(element, {
    delimiters: [
      {left: '$$', right: '$$', display: true},
      {left: '$', right: '$', display: false},
    ],
    throwOnError: false,
  });
}

function renderAskAnswer(answerElement, data) {
  answerElement.innerHTML = `
      <div class="pm-ask-model">${escapeHtml(data.model)}</div>
      <div class="markdown-body">${renderMarkdown(data.answer)}</div>`;
  renderTextMath(answerElement);
}

async function askAboutProblem() {
  const problem = askProblem;
  const questionInput = document.getElementById('pm-ask-input');
  const question = questionInput.value.trim();
  if (!problem || !question) return;
  const askButton = document.getElementById('pm-ask-btn');
  if (askButton.disabled) return;

  const answerElement = appendAskTurn(question);
  setLoading(askButton, true);

  try {
    const data = await fetchJsonOk(
      '/api/problem/ask',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: buildAskRequestBody(problem, question),
      },
      '질문 답변 실패'
    );
    // 기다리는 사이 다른 문제를 열었으면 그 대화에 끼우지 않는다.
    if (askProblem !== problem) return;
    askTurns.push({question, answer: data.answer});
    questionInput.value = '';
    renderAskAnswer(answerElement, data);
  } catch (e) {
    if (askProblem !== problem) return;
    answerElement.innerHTML = `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
  } finally {
    if (askProblem === problem) setLoading(askButton, false);
  }
}

document
  .getElementById('pm-ask-btn')
  .addEventListener('click', askAboutProblem);
document.getElementById('pm-ask-input').addEventListener('keydown', event => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    askAboutProblem();
  }
});
