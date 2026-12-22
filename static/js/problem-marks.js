// 리뷰 기록 창의 즐겨찾기와 메모 — 회차가 아니라 문제에 남긴다(`/api/problem-marks`).

// 마지막 메모 저장. 끝나기 전에 창을 다시 그리면 옛 메모를 읽어 그 위에 덮어쓰게 된다.
let pendingNoteSave = null;

function saveProblemMark(platform, reference, mark) {
  return postJson(
    buildProblemUrl('/api/problem-marks', platform, reference),
    mark,
    '저장하지 못했습니다.'
  );
}

function buildFavoriteButtonHtml(isFavorite) {
  return `<button type="button" id="favorite-btn" class="btn-secondary btn-sm" aria-pressed="${isFavorite}">${isFavorite ? '★ 즐겨찾기' : '☆ 즐겨찾기'}</button>`;
}

function buildNoteHtml(note) {
  return `
      <div class="problem-note">
        <label class="label" for="problem-note">메모</label>
        <textarea id="problem-note" rows="2" maxlength="${APPLICATION_METADATA.max_note_length}"
          placeholder="다음에 볼 때 기억할 것을 적어 두세요.">${escapeHtml(note)}</textarea>
        <div class="draft-row">
          <button type="button" id="problem-note-save" class="btn-secondary btn-sm"
            data-label="메모 저장" data-loading-label="저장 중..." disabled>메모 저장</button>
          <span id="problem-note-status" class="hint" aria-live="polite"></span>
        </div>
      </div>`;
}

function bindFavoriteButton(platform, reference, isFavorite) {
  const button = document.getElementById('favorite-btn');
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const mark = await saveProblemMark(platform, reference, {
        is_favorite: !isFavorite,
      });
      isFavorite = mark.is_favorite;
      button.setAttribute('aria-pressed', String(isFavorite));
      button.textContent = isFavorite ? '★ 즐겨찾기' : '☆ 즐겨찾기';
      loadHistory({keepPage: true});
    } catch (e) {
      alert(e.message);
    } finally {
      button.disabled = false;
      button.focus();
    }
  });
}

function bindNote(platform, reference, savedNote) {
  const input = document.getElementById('problem-note');
  const button = document.getElementById('problem-note-save');
  const status = document.getElementById('problem-note-status');
  const showStatus = (text, isError) => {
    status.textContent = text;
    status.classList.toggle('hint-bad', isError);
  };
  input.addEventListener('input', () => {
    button.disabled = input.value === savedNote;
    showStatus('', false);
  });
  const saveNote = async () => {
    const note = input.value;
    setLoading(button, true);
    try {
      await saveProblemMark(platform, reference, {note});
      savedNote = note;
      showStatus('저장했습니다.', false);
      loadHistory({keepPage: true});
    } catch (e) {
      showStatus(e.message, true);
      // 창을 닫으며 저장한 경우다 — 상태 글자는 보이지 않는다.
      if (!button.offsetParent) alert(`메모 저장 실패: ${e.message}`);
    } finally {
      setLoading(button, false);
      // 저장하는 사이 더 고쳤으면 다시 저장할 수 있게 둔다.
      button.disabled = input.value === savedNote;
    }
  };
  button.addEventListener('click', () => {
    pendingNoteSave = saveNote();
  });
}

/** 저장하지 않은 메모가 있으면 저장한다. 창을 닫거나 다시 그리기 전에 부른다. 저장이 끝나면 풀리는 promise 를 준다. */
function flushProblemNote() {
  const button = document.getElementById('problem-note-save');
  if (button && !button.disabled) button.click();
  return pendingNoteSave;
}

function bindProblemMark(platform, reference, mark) {
  bindFavoriteButton(platform, reference, mark.is_favorite);
  bindNote(platform, reference, mark.note);
}
