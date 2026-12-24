// 코드 리뷰 탭의 쓰다 만 코드 — 에디터는 늘 빈 채로 열고, 저장본이 있으면 '불러오기'를 누를 때만 채운다.
// 문제 뷰어의 임시 저장(viewer-draft.js)과 달리 자동으로 되돌리지 않는다. 저장본은 하나고, 리뷰를 마치면 지운다.
const REVIEW_DRAFT_URL = '/api/drafts/review';
const REVIEW_DRAFT_DELAY_MILLISECONDS = 1500;

const reviewDraftOffer = document.getElementById('review-draft-offer');
const reviewDraftStatus = document.getElementById('review-draft-status');

// 불러올지 지울지 정하지 않은 저장본. 있는 동안은 저장하지 않는다 — 새로 쓴 코드가 저장본을 덮는다.
let offeredReviewDraft = null;
// 저장본을 읽었고 정하지 않은 것이 없을 때만 자동 저장한다.
let canSaveReviewDraft = false;
// 저장하지 않아도 되는 코드 — 서버에 있는 것, 지난 제출에서 불러온 것, 방금 리뷰한 것.
let settledReviewCode = '';
// 이 탭이 서버에 올려 둔 저장본(JSON). 없으면 '' 다 — 다른 곳에 저장된 코드는 번호나 언어를 바꿔도 저장하지 않는다.
let storedReviewDraft = '';
let reviewDraftTimer = null;

function showReviewDraftStatus(text, isError = false) {
  reviewDraftStatus.textContent = text;
  reviewDraftStatus.classList.toggle('hint-bad', isError);
}

function postReviewDraft(draft, keepalive = false) {
  return fetchJsonOk(
    REVIEW_DRAFT_URL,
    {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      keepalive,
      body: JSON.stringify(draft),
    },
    '임시 저장 실패'
  );
}

function readReviewDraft() {
  return {
    code: window.getEditorValue('code-input'),
    language: document.getElementById('code-language').value,
    problem_input: `${platformSelect.value}:${problemIdInput.value.trim()}`,
  };
}

async function saveReviewDraft(keepalive = false) {
  clearTimeout(reviewDraftTimer);
  if (!canSaveReviewDraft) return;
  const draft = readReviewDraft();
  const serialized = JSON.stringify(draft);
  if (
    draft.code === settledReviewCode &&
    (!storedReviewDraft || serialized === storedReviewDraft)
  ) {
    return;
  }
  let data;
  try {
    data = await postReviewDraft(draft, keepalive);
  } catch (e) {
    showReviewDraftStatus(`임시 저장 실패: ${e.message}`, true);
    return;
  }
  settledReviewCode = draft.code;
  storedReviewDraft = data.updated_at ? serialized : '';
  showReviewDraftStatus(
    data.updated_at
      ? `임시 저장됨 ${formatLocalMonthDayTime(data.updated_at)}`
      : ''
  );
}

function scheduleReviewDraftSave() {
  clearTimeout(reviewDraftTimer);
  reviewDraftTimer = setTimeout(
    saveReviewDraft,
    REVIEW_DRAFT_DELAY_MILLISECONDS
  );
}

/** 지금 에디터의 코드를 저장할 필요가 없는 것으로 본다. 지난 제출을 불러온 뒤에 부른다. */
function settleReviewDraft() {
  settledReviewCode = window.getEditorValue('code-input');
  storedReviewDraft = '';
}

/** 리뷰를 마친 코드의 저장본을 지운다. 기다리는 사이 코드를 고쳤거나 정하지 않은 저장본이 있으면 둔다. */
async function finishReviewDraft(reviewedCode) {
  if (window.getEditorValue('code-input').trim() !== reviewedCode) return;
  clearTimeout(reviewDraftTimer);
  settleReviewDraft();
  if (offeredReviewDraft || !canSaveReviewDraft) return;
  try {
    await postReviewDraft({code: ''});
  } catch {
    // 저장본이 남아 다음에 '불러오기'가 한 번 더 보일 뿐이다.
    return;
  }
  showReviewDraftStatus('');
}

function showReviewDraftOffer(draft) {
  offeredReviewDraft = draft;
  canSaveReviewDraft = !draft;
  reviewDraftOffer.classList.toggle('hidden', !draft);
  if (!draft) return;
  const problemInput = draft.problem_input.split(':').slice(1).join(':');
  document.getElementById('review-draft-text').textContent =
    `${formatLocalMonthDayTime(draft.updated_at)}에 쓰다 만 코드가 있습니다` +
    `${problemInput ? ` (문제 ${problemInput})` : ''}. ` +
    '불러오거나 지우기 전에는 새로 쓴 코드가 임시 저장되지 않습니다.';
}

async function loadReviewDraft() {
  if (!window.codeMirrorEditors?.['code-input']) return;
  let draft;
  try {
    draft = await fetchJsonOk(
      REVIEW_DRAFT_URL,
      undefined,
      '임시 저장본 조회 실패'
    );
  } catch (e) {
    showReviewDraftStatus(
      `임시 저장본을 불러오지 못해 자동 저장을 껐습니다: ${e.message}`,
      true
    );
    return;
  }
  showReviewDraftOffer(draft.code ? draft : null);
  if (canSaveReviewDraft) saveReviewDraft();
}

function restoreReviewDraft() {
  if (!confirmEditorOverwrite()) return;
  const draft = offeredReviewDraft;
  const [platform, ...reference] = draft.problem_input.split(':');
  if (platform) platformSelect.value = platform;
  platformSelect.dispatchEvent(new Event('change'));
  problemIdInput.value = reference.join(':');
  problemIdInput.dispatchEvent(new Event('input'));
  // 저장본에는 본문이 없다. 앞 문제의 붙여넣은 본문이 남으면 이 문제가 그 본문으로 리뷰된다.
  document.getElementById('problem-statement').value = '';
  document.getElementById('statement-toggle').open = false;
  const languageSelect = document.getElementById('code-language');
  languageSelect.value = draft.language;
  languageSelect.dispatchEvent(new Event('change'));
  window.setEditorValue('code-input', draft.code);
  settleReviewDraft();
  storedReviewDraft = JSON.stringify(readReviewDraft());
  showReviewDraftOffer(null);
  showReviewDraftStatus('쓰다 만 코드를 불러왔습니다.');
}

async function discardReviewDraft(button) {
  if (!confirm('쓰다 만 코드를 지울까요? 되돌릴 수 없습니다.')) return;
  button.disabled = true;
  try {
    await postReviewDraft({code: ''});
  } catch (e) {
    alert(e.message);
    return;
  } finally {
    button.disabled = false;
  }
  showReviewDraftOffer(null);
  // 정하기 전에 새로 쓴 코드가 있으면 이제 저장한다.
  saveReviewDraft();
}

document
  .getElementById('review-draft-restore')
  .addEventListener('click', restoreReviewDraft);
document
  .getElementById('review-draft-discard')
  .addEventListener('click', event => discardReviewDraft(event.currentTarget));
window.codeMirrorEditors?.['code-input']?.on('change', scheduleReviewDraftSave);
platformSelect.addEventListener('change', scheduleReviewDraftSave);
problemIdInput.addEventListener('input', scheduleReviewDraftSave);
document
  .getElementById('code-language')
  .addEventListener('change', scheduleReviewDraftSave);
// 앱을 떠나면 기다리는 저장이 사라진다 — 바로 보낸다.
window.addEventListener('pagehide', () => saveReviewDraft(true));
loadReviewDraft();
