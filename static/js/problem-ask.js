// 문제 뷰어 질문 — 열린 문제의 본문과 질문(앞선 대화 포함)을 /api/problem/ask 로 보내 답을 쌓는다.
// 대화는 문제를 열 때마다 새로 시작한다. 서버는 대화를 저장하지 않아 앞선 문답을 매번 함께 보낸다.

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

// openProblemModal 이 문제를 열 때 부른다. 본문이 뜨기 전에는 질문 탭을 누를 수 없다(problem-panels.js).
function resetProblemAsk(problem) {
  askProblem = problem;
  askTurns = [];
  document.getElementById('pm-ask-thread').innerHTML = '';
  document.getElementById('pm-ask-input').value = '';
  setLoading(document.getElementById('pm-ask-btn'), false);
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
    <div class="pm-ask-question">${escapeHtml(question)}</div>
    <div class="pm-ask-answer"><span class="spinner spinner-sm"></span> 답을 기다리는 중...</div>`;
  document.getElementById('pm-ask-thread').appendChild(turnElement);
  return turnElement.querySelector('.pm-ask-answer');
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
    history: askTurns
      .slice(-APPLICATION_METADATA.max_ask_turn_count)
      .map(turn => ({
        question: turn.question,
        answer: turn.answer.slice(
          0,
          APPLICATION_METADATA.max_answer_characters
        ),
      })),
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
  questionInput.value = '';
  setLoading(askButton, true);

  let data;
  try {
    data = await fetchJsonOk(
      '/api/problem/ask',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: buildAskRequestBody(problem, question),
      },
      '질문 답변 실패'
    );
  } catch (e) {
    if (askProblem !== problem) return;
    answerElement.innerHTML = `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
    // 다시 보낼 수 있게 되돌린다. 기다리는 사이 새로 쓴 글은 덮어쓰지 않는다.
    if (!questionInput.value.trim()) questionInput.value = question;
    return;
  } finally {
    if (askProblem === problem) setLoading(askButton, false);
  }
  // 기다리는 사이 다른 문제를 열었으면 그 대화에 끼우지 않는다.
  if (askProblem !== problem) return;
  askTurns.push({question, answer: data.answer});
  renderAskAnswer(answerElement, data);
}

document
  .getElementById('pm-ask-btn')
  .addEventListener('click', askAboutProblem);
document.getElementById('pm-ask-input').addEventListener('keydown', event => {
  // 한글을 조합하는 중의 Enter 는 글자를 확정하는 키다.
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
  // 화면 키보드로는 Shift+Enter 를 치기 어려워, 손가락이 주 입력인 기기에서는 Enter 를 줄바꿈으로 둔다.
  const isTouchDevice = window.matchMedia('(pointer: coarse)').matches;
  if (isTouchDevice && !event.ctrlKey && !event.metaKey) return;
  event.preventDefault();
  askAboutProblem();
});
