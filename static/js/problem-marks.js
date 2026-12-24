// 즐겨찾기와 메모 — 회차가 아니라 문제에 남긴다(`/api/problem-marks`). 기록 창과 문제 풀이 창의 메모 탭이 함께 쓴다.

// 마지막 메모 저장. 끝나기 전에 창을 다시 그리면 옛 메모를 읽어 그 위에 덮어쓰게 된다.
let pendingNoteSave = Promise.resolve();

function saveProblemMark(platform, reference, mark) {
  return postJson(
    buildProblemUrl('/api/problem-marks', platform, reference),
    mark,
    '저장하지 못했습니다.'
  );
}

function buildFavoriteButtonHtml() {
  return '<button type="button" class="btn-secondary btn-sm" data-favorite></button>';
}

function buildNoteHtml(note) {
  return `
      <div>
        <textarea rows="4" maxlength="${APPLICATION_METADATA.max_note_characters}" aria-label="메모" data-note
          placeholder="다음에 볼 때 기억할 것을 적어 두세요.">${escapeHtml(note)}</textarea>
        <div class="action-row">
          <button type="button" class="btn-secondary btn-sm" data-note-save
            data-label="메모 저장" data-loading-label="저장 중..." disabled>메모 저장</button>
          <span class="action-msg" aria-live="polite" data-note-status></span>
        </div>
      </div>`;
}

function showFavorite(button, isFavorite) {
  button.innerHTML = `${buildIconHtml(isFavorite ? 'star-on' : 'star')} 즐겨찾기`;
  button.setAttribute('aria-pressed', String(isFavorite));
}

function bindFavoriteButton(button, platform, reference, isFavorite) {
  showFavorite(button, isFavorite);
  button.addEventListener('click', async () => {
    button.disabled = true;
    let mark;
    try {
      mark = await saveProblemMark(platform, reference, {
        is_favorite: !isFavorite,
      });
    } catch (e) {
      alert(e.message);
      return;
    } finally {
      button.disabled = false;
      button.focus();
    }
    isFavorite = mark.is_favorite;
    showFavorite(button, isFavorite);
    loadHistory({keepPage: true});
  });
}

function bindNote(container, platform, reference, savedNote) {
  const input = container.querySelector('[data-note]');
  const button = container.querySelector('[data-note-save]');
  const status = container.querySelector('[data-note-status]');
  const showStatus = (text, isError) => {
    status.textContent = text;
    status.classList.toggle('bad', isError);
  };
  input.addEventListener('input', () => {
    // 저장에 실패한 채 닫힌 창의 옛 메모를 버린다. 남겨 두면 flushProblemNote 가 새 메모 위에 저장한다.
    document.querySelectorAll('[data-note-save]').forEach(noteButton => {
      noteButton.disabled = true;
    });
    button.disabled = input.value === savedNote;
    showStatus('', false);
  });
  const saveNote = async () => {
    const note = input.value;
    setLoading(button, true);
    let errorMessage = '';
    try {
      await saveProblemMark(platform, reference, {note});
    } catch (e) {
      errorMessage = e.message;
    }
    if (!errorMessage) savedNote = note;
    setLoading(button, false);
    // 저장하는 사이 더 고쳤으면 다시 저장할 수 있게 둔다.
    button.disabled = input.value === savedNote;
    showStatus(errorMessage || '저장했습니다.', Boolean(errorMessage));
    if (!errorMessage) loadHistory({keepPage: true});
    // 창을 닫으며 저장한 경우다 — 상태 글자는 보이지 않는다.
    else if (!button.offsetParent) alert(`메모 저장 실패: ${errorMessage}`);
  };
  button.addEventListener('click', () => {
    pendingNoteSave = saveNote();
  });
}

/** 저장하지 않은 메모가 있으면 저장한다. 창을 닫거나 다시 그리기 전에 부른다. 저장이 끝나면 풀리는 promise 를 준다. */
function flushProblemNote() {
  document
    .querySelectorAll('[data-note-save]:not(:disabled)')
    .forEach(button => button.click());
  return pendingNoteSave;
}

/** container 안의 즐겨찾기 버튼과 메모를 배선한다. */
function bindProblemMark(container, platform, reference, mark) {
  bindFavoriteButton(
    container.querySelector('[data-favorite]'),
    platform,
    reference,
    mark.is_favorite
  );
  bindNote(container, platform, reference, mark.note);
}
