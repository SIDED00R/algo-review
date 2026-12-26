// 코드 연습장 — 풀이와 별개로 코드 조각을 입력값과 함께 실행해 보는 창. 왼쪽 메뉴와 문제 풀이 창의 머리줄에서 연다.
// 뒤 화면을 막지 않아 문제문·풀이 에디터를 그대로 쓸 수 있고, 머리 줄을 끌어 옮긴다. 닫으면 숨기기만 하므로
// 코드·입력·결과는 새로고침 전까지 남는다. 실행은 예제 실행과 같은 /api/execute 다.
(function () {
  const scratchWindow = document.getElementById('scratch-window');
  const head = document.getElementById('scratch-head');
  const runButton = document.getElementById('scratch-run-btn');
  const languageSelect = document.getElementById('scratch-language');
  const standardInputField = document.getElementById('scratch-stdin');
  const resultElement = document.getElementById('scratch-result');
  // 처음 열 때 오른쪽 아래에 둔다. 그 뒤로는 사용자가 옮긴 자리를 유지한다.
  const EDGE_GAP_PIXELS = 16;
  // 판정은 예제 실행과 같다(viewer-samples.js). 비교할 기대 출력이 없어 exit 0 은 '통과'가 아니라 '정상 종료'다.
  const VERDICT_LABELS = {...SAMPLE_VERDICT_LABELS, pass: '정상 종료'};

  let isPlaced = false;
  let dragOffset = null;

  // 창 전체가 뷰포트 안에 남도록 자리를 누른다. 창이 뷰포트보다 크면(max-width/height 가 막는다) 0 이다.
  function moveTo(leftPixels, topPixels) {
    const maxLeftPixels = Math.max(
      0,
      document.documentElement.clientWidth - scratchWindow.offsetWidth
    );
    const maxTopPixels = Math.max(
      0,
      document.documentElement.clientHeight - scratchWindow.offsetHeight
    );
    scratchWindow.style.left = `${Math.min(Math.max(0, leftPixels), maxLeftPixels)}px`;
    scratchWindow.style.top = `${Math.min(Math.max(0, topPixels), maxTopPixels)}px`;
  }

  function keepInView() {
    if (scratchWindow.classList.contains('hidden')) return;
    const rectangle = scratchWindow.getBoundingClientRect();
    moveTo(rectangle.left, rectangle.top);
  }

  function openScratchWindow() {
    closeNavigation();
    if (!scratchWindow.classList.contains('hidden')) {
      window.codeMirrorEditors['scratch-code']?.focus();
      return;
    }
    scratchWindow.classList.remove('hidden');
    if (isPlaced) {
      keepInView();
    } else {
      isPlaced = true;
      moveTo(
        document.documentElement.clientWidth -
          scratchWindow.offsetWidth -
          EDGE_GAP_PIXELS,
        document.documentElement.clientHeight -
          scratchWindow.offsetHeight -
          EDGE_GAP_PIXELS
      );
    }
  }

  function closeScratchWindow() {
    scratchWindow.classList.add('hidden');
  }

  function renderResult(result) {
    // 출력 비교 없이 종료 상태만 가른다 — matched 를 참으로 준다.
    const verdict = getSampleVerdict(result, true);
    const exitHtml =
      result.exit_code !== 0
        ? `<span class="tc-exit">exit ${result.exit_code}</span>`
        : '';
    const standardOutput = result.stdout || '';
    const standardOutputHtml = standardOutput
      ? `<pre class="code-block">${escapeHtml(standardOutput)}</pre>`
      : '<p class="hint">출력 없음</p>';
    const errorOutputHtml = result.stderr
      ? `
      <span class="label">오류 출력</span>
      <pre class="code-block">${escapeHtml(result.stderr)}</pre>`
      : '';
    return `
      <div class="test-case ${verdict === 'pass' ? 'pass' : 'fail'}">
        <span class="tc-badge">${VERDICT_LABELS[verdict]}</span>
        <span class="tc-time">${result.elapsed_milliseconds}ms</span>${exitHtml}
      </div>
      <span class="label">출력</span>
      ${standardOutputHtml}${errorOutputHtml}`;
  }

  // 실행 중에는 버튼이 막혀 있어 한 번에 하나만 돈다. 창을 닫아도 노드는 남으므로 늦은 응답이 그대로 그려진다.
  async function runScratchCode() {
    const code = window.getEditorValue('scratch-code');
    if (!code.trim()) {
      resultElement.innerHTML =
        '<div class="alert">코드를 먼저 써 주세요.</div>';
      return;
    }
    // 포커스를 가진 버튼을 막으면 포커스가 body 로 떨어진다 — 먼저 에디터로 옮긴다.
    if (document.activeElement === runButton) {
      window.codeMirrorEditors['scratch-code']?.focus();
    }
    runButton.disabled = true;
    runButton.textContent = '실행 중...';
    resultElement.innerHTML =
      '<div class="test-case pending"><span class="spinner spinner-sm"></span> 실행 중...</div>';
    let result;
    try {
      result = await fetchJsonOk(
        '/api/execute',
        {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            code,
            language: languageSelect.value,
            stdin: standardInputField.value,
            timeout_seconds: 5,
          }),
        },
        '실행 실패'
      );
    } catch (e) {
      resultElement.innerHTML = `<div class="alert alert-error">${escapeHtml(e.message)}</div>`;
      return;
    } finally {
      runButton.disabled = false;
      runButton.textContent = '실행';
    }
    resultElement.innerHTML = renderResult(result);
  }

  // ── 끌어서 옮기기 ── 포인터 캡처라 커서가 창 밖으로 빨리 나가도 놓치지 않는다.
  head.addEventListener('pointerdown', event => {
    if (event.button !== 0 || event.target.closest('button, .dropdown')) return;
    const rectangle = scratchWindow.getBoundingClientRect();
    dragOffset = {
      x: event.clientX - rectangle.left,
      y: event.clientY - rectangle.top,
    };
    head.setPointerCapture(event.pointerId);
  });
  head.addEventListener('pointermove', event => {
    if (!dragOffset || !head.hasPointerCapture(event.pointerId)) return;
    moveTo(event.clientX - dragOffset.x, event.clientY - dragOffset.y);
  });
  for (const eventType of ['pointerup', 'pointercancel']) {
    head.addEventListener(eventType, () => {
      dragOffset = null;
    });
  }

  // 창이 보이게 되거나(숨김 0×0 → 실제 크기) 사용자가 크기를 바꾸면 에디터를 다시 잰다 — 숨긴 채 만든
  // CodeMirror 는 크기를 0 으로 잰다. 창이나 뷰포트가 바뀌면 화면 밖으로 나간 부분을 되돌린다.
  new ResizeObserver(() => {
    if (scratchWindow.classList.contains('hidden')) return;
    window.codeMirrorEditors['scratch-code']?.refresh();
    keepInView();
  }).observe(scratchWindow);
  window.addEventListener('resize', keepInView);
  // 스크롤바가 생기거나 없어져 화면 폭이 바뀔 때는 resize 가 나지 않는다.
  new ResizeObserver(keepInView).observe(document.documentElement);

  document
    .getElementById('scratch-open-btn')
    .addEventListener('click', openScratchWindow);
  document
    .getElementById('pm-scratch-btn')
    .addEventListener('click', openScratchWindow);
  document
    .getElementById('scratch-close-btn')
    .addEventListener('click', closeScratchWindow);
  runButton.addEventListener('click', runScratchCode);

  registerModal('scratch-window', closeScratchWindow, {
    initialFocus: '#scratch-code textarea',
    escapeCloses: false,
  });
})();
