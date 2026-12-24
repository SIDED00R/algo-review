// 에디터 임시 저장 — 작성 중인 코드를 서버(`/api/drafts/{key}`)에 자동 저장하고 다시 열 때 복원한다.
// 문제 뷰어 에디터만 저장한다. 키는 문제마다 `{platform}:{reference}` 고, 언어별 풀이 모드는 언어마다
// `{platform}:{reference}:{language}` 다. 코드 리뷰 탭 에디터는 `review-draft.js` 가 저장한다.
(function () {
  // 입력이 멎고 이만큼 뒤에 저장한다.
  const DEBOUNCE_MILLISECONDS = 1500;
  // 첫 변경 후 이만큼 지나면 디바운스를 더 밀지 않고 저장한다.
  const MAX_WAIT_MILLISECONDS = 5000;

  // 저장할 에디터와 그 언어 select. 언어도 함께 저장해 복원 때 되돌린다.
  const LANGUAGE_SELECT_IDS = {
    'pm-code': 'pm-language',
  };

  // editorId → 바인딩 상태.
  const drafts = {};

  function getDraftState(editorId) {
    if (!drafts[editorId]) {
      drafts[editorId] = {
        key: null, // null 이면 저장하지 않는다(바인딩 전·해제 후)
        token: 0, // 자리 세대. 늦게 온 응답을 버리는 데 쓴다
        savedCode: '', // 서버에 있다고 아는 코드. 언어까지 같으면 자동 저장하지 않는다
        savedLanguage: '', // savedCode 와 함께 저장된 언어
        loaded: false, // 저장본을 읽었거나 버튼으로 저장했는지. 그때만 자동 저장한다
        timer: null,
        dirtySinceMilliseconds: 0,
        blankCode: '', // setDraftBlank 로 받은 코드
        problem: null, // 저장본에 담을 title·tierName 을 든 객체. 제목이 나중에 바뀌어 저장할 때 읽는다
        pendingSave: null, // 자리를 떠나며 보낸 저장. 이것이 끝난 뒤에 저장본을 읽는다
      };
    }
    return drafts[editorId];
  }

  /** 상태를 새 자리로 옮기고 그 자리의 세대를 돌려준다. */
  function resetDraftState(state, key, problem) {
    clearTimeout(state.timer);
    state.key = key;
    state.problem = problem;
    state.savedCode = '';
    state.savedLanguage = '';
    state.blankCode = '';
    state.loaded = false;
    state.dirtySinceMilliseconds = 0;
    return ++state.token;
  }

  /** 저장본을 읽는 동안 입력을 막는다. 그 사이 쓴 글자가 있으면 복원이 막히고, 다음 자동 저장이 저장본을 덮는다. */
  function lockEditor(editorId, isLocked) {
    window.codeMirrorEditors[editorId].setOption('readOnly', isLocked);
  }

  function setDraftStatus(editorId, text, isError) {
    const statusElement = document.getElementById(`${editorId}-draft-status`);
    if (!statusElement) return;
    statusElement.textContent = text;
    statusElement.classList.toggle('hint-bad', !!isError);
  }

  /** 저장 시각을 보는 사람의 시간대 `HH:MM` 으로. 저장값은 UTC 다. */
  function formatDraftTime(updatedAt) {
    const date = parseStoredTime(updatedAt);
    if (!date) return '';
    return `${padTwoDigits(date.getHours())}:${padTwoDigits(date.getMinutes())}`;
  }

  function getDraftLanguage(editorId) {
    const select = document.getElementById(LANGUAGE_SELECT_IDS[editorId]);
    return (select && select.value) || '';
  }

  /** 복원한 언어를 select 에 되돌린다. */
  function applyDraftLanguage(editorId, language) {
    const select = document.getElementById(LANGUAGE_SELECT_IDS[editorId]);
    if (!select || !language) return;
    // select 에 없는 값을 대입하면 조용히 실패해 selectedIndex 가 -1 이 된다.
    if (![...select.options].some(option => option.value === language)) return;
    select.value = language;
    // 프로그램으로 바꾼 값은 change 를 발화시키지 않는다 — 에디터 모드 전환이 그 이벤트에 걸려 있다.
    select.dispatchEvent(new Event('change'));
  }

  /** 서버의 저장본과 같은 내용인지. 코드가 비었으면 언어는 보지 않는다. */
  function isDraftSaved(state, code, language) {
    return (
      code === state.savedCode && (!code || language === state.savedLanguage)
    );
  }

  function buildSaveRequest(problem, code, language, keepalive) {
    return {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      keepalive,
      body: JSON.stringify({
        code,
        language,
        title: problem.title || '',
        tier_name: problem.tierName || '',
      }),
    };
  }

  /**
   * 지금 내용을 임시 저장한다.
   * @param {string} editorId
   * @param {boolean} manual  '저장' 버튼 경로. 자동 저장이 꺼진 자리도 저장한다.
   * @param {boolean} [keepalive]  페이지를 떠나며 보내는 저장. 본문이 64KB 를 넘으면 브라우저가 거절하므로 평소에는 켜지 않는다.
   */
  async function saveDraft(editorId, manual, keepalive = false) {
    const state = getDraftState(editorId);
    clearTimeout(state.timer);
    state.dirtySinceMilliseconds = 0;
    if (!state.key) return;
    // 저장본을 읽는 중이면 에디터가 아직 비어 있다 — 버튼으로 저장해도 저장본이 지워진다.
    if (window.codeMirrorEditors[editorId].isReadOnly()) return;
    // 저장본을 읽지 못한 자리는 자동으로 쓰지 않는다.
    if (!state.loaded && !manual) return;
    let code = window.getEditorValue(editorId);
    if (state.blankCode && code === state.blankCode) code = '';
    const language = getDraftLanguage(editorId);
    if (isDraftSaved(state, code, language) && !manual) return;
    const key = state.key;
    const token = state.token;
    setDraftStatus(editorId, '임시 저장 중...');
    let data;
    try {
      data = await fetchJsonOk(
        `/api/drafts/${encodeURIComponent(key)}`,
        buildSaveRequest(state.problem, code, language, keepalive),
        '임시 저장 실패'
      );
    } catch (e) {
      if (token !== state.token) return;
      setDraftStatus(editorId, `임시 저장 실패: ${e.message}`, true);
      return;
    }
    if (token !== state.token) return; // 그 사이 다른 자리로 옮겼다
    state.savedCode = code;
    state.savedLanguage = language;
    state.loaded = true;
    // updated_at 이 없으면 서버가 빈 코드를 받아 저장본을 지운 것이다.
    setDraftStatus(
      editorId,
      data.updated_at
        ? `임시 저장됨 ${formatDraftTime(data.updated_at)}`
        : '저장할 코드가 없어 임시 저장본을 지웠습니다'
    );
  }

  function scheduleDraftSave(editorId) {
    const state = getDraftState(editorId);
    if (!state.key) return;
    if (!state.dirtySinceMilliseconds) {
      state.dirtySinceMilliseconds = Date.now();
    }
    clearTimeout(state.timer);
    if (Date.now() - state.dirtySinceMilliseconds >= MAX_WAIT_MILLISECONDS) {
      saveDraft(editorId, false);
      return;
    }
    state.timer = setTimeout(
      () => saveDraft(editorId, false),
      DEBOUNCE_MILLISECONDS
    );
  }

  /**
   * 주어진 코드를 빈 코드로 취급하게 한다 — 프로그램이 채운 기본 코드(문제 스텁)가 손대지 않은 채
   * 저장되지 않게 하고, 그 상태로 저장하면 기존 저장본을 지운다. 바인딩된 자리에서만 뜻이 있다.
   */
  function setDraftBlank(editorId, code) {
    const state = getDraftState(editorId);
    if (!state.key) return;
    state.blankCode = code;
  }

  // 조회한 저장본을 에디터에 되돌린다. 에디터에 이미 내용이 있으면 덮지 않는다.
  function restoreDraft(editorId, data) {
    if (data.code && !window.getEditorValue(editorId).trim()) {
      applyDraftLanguage(editorId, data.language);
      window.setEditorValue(editorId, data.code);
      // 에디터는 들여쓰기를 탭으로 바꾸고, 선택지에 없는 언어는 되돌리지 못한다. 화면의 값을 기준으로 삼아야
      // 열기만 한 저장본이 다시 저장되지 않는다.
      const state = getDraftState(editorId);
      state.savedCode = window.getEditorValue(editorId);
      state.savedLanguage = getDraftLanguage(editorId);
      state.problem.draftLanguage = data.language;
      setDraftStatus(
        editorId,
        `임시 저장본을 불러왔습니다 (${formatDraftTime(data.updated_at)})`
      );
      return;
    }
    setDraftStatus(
      editorId,
      data.updated_at ? `임시 저장됨 ${formatDraftTime(data.updated_at)}` : ''
    );
  }

  /** 에디터를 임시 저장 키에 붙이고, 저장본이 있으면 복원한다. 조회가 끝나면 resolve 된다.
   *  problem 의 title·tierName 은 저장본에 함께 담겨 홈의 '이어서 풀기' 목록에 보인다. */
  async function bindDraft(editorId, key, problem) {
    // 에디터가 없으면(CodeMirror 미로드) 붙지 않는다.
    if (!window.codeMirrorEditors?.[editorId]) return;
    const state = getDraftState(editorId);
    const token = resetDraftState(state, key, problem);
    lockEditor(editorId, true);
    setDraftStatus(editorId, '임시 저장본 확인 중...');

    let data;
    try {
      await state.pendingSave;
      data = await fetchJsonOk(
        `/api/drafts/${encodeURIComponent(key)}`,
        undefined,
        '임시 저장본 조회 실패'
      );
    } catch (e) {
      if (token !== state.token) return;
      lockEditor(editorId, false);
      // loaded 를 세우지 않는다 — 이 자리는 '저장' 버튼으로만 저장된다.
      setDraftStatus(
        editorId,
        `임시 저장본을 불러오지 못해 자동 저장을 껐습니다: ${e.message}`,
        true
      );
      return;
    }
    if (token !== state.token) return;

    lockEditor(editorId, false);
    state.loaded = true;
    state.savedCode = data.code || '';
    restoreDraft(editorId, data);
  }

  /** 자리를 떠난다 — 대기 중인 변경을 보내고 키를 바로 뗀다. 보낸 저장이 끝나면 resolve 된다. */
  async function unbindDraft(editorId) {
    const state = getDraftState(editorId);
    if (!state.key) return;
    const saved = saveDraft(editorId, false);
    // 앞의 저장도 이어서 기다린다 — 다른 문제를 거쳐 금방 돌아오면 그 저장이 아직 끝나지 않았을 수 있다.
    state.pendingSave = Promise.all([state.pendingSave, saved]);
    state.key = null;
    state.token++;
    lockEditor(editorId, false);
    setDraftStatus(editorId, '');
    await saved;
  }

  window.bindDraft = bindDraft;
  window.unbindDraft = unbindDraft;
  window.setDraftBlank = setDraftBlank;

  Object.keys(LANGUAGE_SELECT_IDS).forEach(editorId => {
    const editor = window.codeMirrorEditors[editorId];
    if (!editor) return;
    // CodeMirror 는 setValue 도 change 로 알린다.
    editor.on('change', () => scheduleDraftSave(editorId));
    document
      .getElementById(LANGUAGE_SELECT_IDS[editorId])
      ?.addEventListener('change', () => scheduleDraftSave(editorId));
    document
      .getElementById(`${editorId}-draft-btn`)
      ?.addEventListener('click', () => saveDraft(editorId, true));
    // 앱을 떠나면 디바운스를 기다릴 수 없다 — 대기 중인 변경을 바로 보낸다.
    window.addEventListener('pagehide', () => saveDraft(editorId, false, true));
  });
})();
