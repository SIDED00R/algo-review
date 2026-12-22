// ⌘K 팔레트 — 탭 이동과 '지난 제출 불러오기', 번호로 문제 열기.
// 내부 이름이 많아 IIFE 로 감싼다(최상위 const 이름이 겹치면 전체 스크립트가 죽는다).
(function () {
  const TABS = [
    ['home', '홈'],
    ['review', '코드 리뷰'],
    ['recommend', '문제 추천'],
    ['themes', '테마별 문제'],
    ['stats', '통계'],
    ['report', '종합 리포트'],
    ['history', '리뷰 기록'],
    ['import', '기록 가져오기'],
  ];
  const ROOT_PLACEHOLDER = '할 일이나 문제 번호를 입력하세요';

  const overlay = document.getElementById('cmdk');
  if (!overlay) return;
  const input = document.getElementById('cmdk-input');
  const listElement = document.getElementById('cmdk-list');
  const crumbElement = document.getElementById('cmdk-crumb');
  const noticeElement = document.getElementById('cmdk-notice');

  let mode = 'root'; // root | problems | ledger
  let rows = []; // 실행 가능한 항목만 [{label, description, run}]
  // 실행할 수 없는 안내 한 줄. rows 에 섞으면 ↑↓ 가 멈추는 죽은 항목이 된다.
  let notice = '';
  let cursor = 0;
  // 검색은 서버가 한다 — 전 목록을 받아 거르면 팔레트를 열 때마다 리뷰 수에 비례한
  // 응답을 받고 정작 40건만 쓴다.

  function isOpen() {
    return !overlay.classList.contains('hidden');
  }

  function setCrumb(text) {
    crumbElement.textContent = text || '';
    crumbElement.classList.toggle('hidden', !text);
  }

  /** 항목과 안내를 한 번에 갈아 끼운다 — 둘이 따로 놀면 옛 안내가 새 목록 밑에 남는다. */
  function setRows(newRows, message = '') {
    rows = newRows;
    notice = message;
    cursor = 0;
  }

  function render() {
    cursor = Math.max(0, Math.min(cursor, rows.length - 1));
    // 목록 안에 있던 포커스는 재렌더로 <body> 에 떨어진다 — 활성 항목으로 되돌린다.
    const hadListFocus = listElement.contains(document.activeElement);
    const noticeText = notice || (rows.length ? '' : '결과가 없습니다.');
    listElement.innerHTML = rows
      .map(
        (row, i) => `
          <li role="presentation">
            <button type="button" role="option" id="cmdk-opt-${i}" aria-selected="${i === cursor}"
                    class="cmdk-item ${i === cursor ? 'active' : ''}" data-idx="${i}">
              <span class="cmdk-item-label">${escapeHtml(row.label)}</span>
              ${row.description ? `<span class="cmdk-item-meta">${escapeHtml(row.description)}</span>` : ''}
            </button>
          </li>`
      )
      .join('');
    noticeElement.textContent = noticeText;
    noticeElement.classList.toggle('hidden', !noticeText);
    input.setAttribute(
      'aria-activedescendant',
      rows.length ? `cmdk-opt-${cursor}` : ''
    );
    listElement.querySelectorAll('.cmdk-item').forEach(itemButton => {
      itemButton.addEventListener('click', () =>
        runRow(Number(itemButton.dataset.idx))
      );
    });
    listElement
      .querySelector('.cmdk-item.active')
      ?.scrollIntoView({block: 'nearest'});
    // 목록 교체로 포커스가 <body> 로 떨어진다. 노드 제거는 focusout 이 없어 직접 부른다.
    recoverModalFocus(overlay);
    if (hadListFocus) listElement.querySelector('.cmdk-item.active')?.focus();
  }

  function buildRootRows(query) {
    const items = [
      {
        label: '지난 제출 불러오기',
        description: '기록에서 코드 가져오기',
        run: () => showProblems(),
      },
    ];
    TABS.forEach(([key, label]) =>
      items.push({
        label,
        description: '이동',
        run: () => {
          // 팔레트와 함께 문제 뷰어도 닫는다. 남기면 옮긴 탭을 뷰어가 덮고 있다.
          closeOpenModals();
          activateTab(key);
        },
      })
    );
    items.push({
      label: '테마 전환',
      description:
        document.documentElement.getAttribute('data-theme') === 'light'
          ? '다크로'
          : '라이트로',
      run: () => {
        closePalette();
        document.getElementById('theme-toggle').click();
      },
    });
    const normalizedQuery = query.trim().toLowerCase();
    if (!normalizedQuery) return items;
    return [
      ...buildOpenProblemRows(query.trim()),
      ...items.filter(item =>
        item.label.toLowerCase().includes(normalizedQuery)
      ),
    ];
  }

  /** 입력이 문제 번호 모양인 플랫폼마다 '열기' 항목을 만든다. 숫자만이면 백준과 LeetCode 둘 다다. */
  function buildOpenProblemRows(reference) {
    return APPLICATION_METADATA.platforms
      .map(platform => platform.id)
      .filter(platform =>
        getPlatformSpecification(platform).referencePattern.test(reference)
      )
      .map(platform => ({
        label: `${getPlatformSpecification(platform).label} ${reference} 열기`,
        description: '문제 뷰어',
        run: () => openProblem(platform, reference),
      }));
  }

  // 세대 토큰 — 조회가 늦게 끝나면 이미 다른 모드로 넘어간 팔레트를 덮는다.
  let paletteToken = 0;

  async function openProblem(platform, reference) {
    const token = ++paletteToken;
    setRows([], '문제 찾는 중...');
    render();
    try {
      const problem = await lookupProblem(platform, reference);
      if (token !== paletteToken) return;
      // 팔레트는 문제 뷰어 위에서도 열린다 — 열린 뷰어를 닫아 쓰던 코드를 임시 저장한 뒤 새 문제를 연다.
      closeOpenModals();
      // 닫힌 창의 포커스 복원(마이크로태스크)이 끝난 뒤에 연다 — 같은 틱에 열면 그 복원이 포커스를 뷰어 뒤로 가져간다.
      queueMicrotask(() =>
        openProblemModal(
          problem.platform,
          problem.problem_reference,
          problem.title,
          problem.tier_name
        )
      );
    } catch (e) {
      if (token !== paletteToken) return;
      setRows(buildRootRows(input.value), e.message);
      render();
    }
  }

  const PALETTE_RESULT_LIMIT = 40;

  function showProblems() {
    mode = 'problems';
    setCrumb('제출 불러오기');
    input.value = '';
    input.placeholder = '문제 번호 · 제목 · 태그로 검색';
    return searchProblems('');
  }

  // 검색어마다 서버에 묻는다. 입력이 멈춘 뒤 한 번만 나가도록 refresh 쪽에서 묶는다.
  async function searchProblems(query) {
    const token = ++paletteToken;
    setRows([], '불러오는 중...');
    render();
    try {
      const data = await fetchJsonOk(
        `/api/reviews/grouped?${buildListQuery({query, per_page: PALETTE_RESULT_LIMIT})}`,
        undefined,
        '기록 조회 실패'
      );
      if (token !== paletteToken) return;
      const foundProblems = data.problems || [];
      const remainingCount = (data.total || 0) - foundProblems.length;
      setRows(
        foundProblems.map(problem => ({
          label: `${getProblemLabel(problem)}. ${problem.title}`,
          description: `제출 ${problem.submission_count || 0}회 · ${formatLocalDate(problem.last_submitted)}`,
          run: () => showLedger(problem),
        })),
        remainingCount > 0
          ? `그 외 ${remainingCount}건 — 검색어를 좁혀주세요`
          : ''
      );
      render();
    } catch (e) {
      if (token !== paletteToken) return;
      setRows([], e.message);
      render();
    }
  }

  function buildLedgerRows(reviews) {
    const attemptCount = reviews.length;
    return reviews.map((review, i) => ({
      label: `#${attemptCount - i}  ${formatLocalDate(review.created_at)}  ${review.complexity || '-'}`,
      description: getEfficiencyLabel(review.efficiency),
      run: () => {
        if (!confirmEditorOverwrite()) return;
        closeOpenModals();
        fillReviewForm(review, attemptCount - i, attemptCount);
      },
    }));
  }

  async function showLedger(problem) {
    const token = ++paletteToken;
    mode = 'ledger';
    const platform = problem.platform || 'boj';
    const problemReference =
      problem.problem_reference || String(problem.problem_id || '');
    setCrumb(`${getProblemLabel(problem)}. ${problem.title} — 회차 선택`);
    input.value = '';
    input.placeholder = '회차를 고르세요';
    setRows([], '불러오는 중...');
    render();
    try {
      const data = await fetchJsonOk(
        `/api/reviews/problem/${encodeURIComponent(platform)}/${encodeURIComponent(problemReference)}`,
        undefined,
        '기록 조회 실패'
      );
      if (token !== paletteToken) return;
      const reviews = data.reviews || [];
      setRows(
        buildLedgerRows(reviews),
        reviews.length ? '' : '기록이 없습니다.'
      );
      render();
    } catch (e) {
      if (token !== paletteToken) return;
      setRows([], e.message);
      render();
    }
  }

  // 문제 검색은 서버로 나가므로 입력이 멈춘 뒤 한 번만 보낸다.
  const scheduleProblemSearch = debounce(query => searchProblems(query), 200);

  function refresh() {
    if (mode === 'root') {
      // 찾는 중이던 문제는 버린다 — 입력을 고친 뒤에 옛 문제가 열린다.
      paletteToken++;
      setRows(buildRootRows(input.value));
      render();
      return;
    }
    if (mode === 'problems') {
      scheduleProblemSearch(input.value);
      return;
    }
    // ledger 는 회차가 몇 개뿐이라 검색으로 걸러내지 않는다.
    cursor = 0;
    render();
  }

  function runRow(index) {
    const row = rows[index];
    if (row) row.run();
  }

  function openPalette() {
    overlay.classList.remove('hidden');
    mode = 'root';
    setCrumb('');
    input.value = '';
    input.placeholder = ROOT_PLACEHOLDER;
    refresh();
    // 포커스 이동·복원은 modal-accessibility 에 맡긴다(registerModal 의 initialFocus).
    // 직접 input.focus() 하면 공통 모듈이 '열기 전 포커스' 로 자기 자신을 기억한다.
  }

  function closePalette() {
    // 진행 중인 조회를 무효화한다 — 닫는 사이 도착한 응답이 다시 연 팔레트에 렌더된다.
    paletteToken++;
    overlay.classList.add('hidden');
  }

  function goBack() {
    if (mode === 'ledger') {
      showProblems();
      return true;
    }
    if (mode === 'problems') {
      paletteToken++;
      mode = 'root';
      setCrumb('');
      input.value = '';
      input.placeholder = ROOT_PLACEHOLDER;
      refresh();
      return true;
    }
    return false;
  }

  input.addEventListener('input', refresh);

  overlay.addEventListener('keydown', event => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      cursor++;
      render();
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      cursor--;
      render();
    }
    // 버튼에서 올라온 Enter 는 기본 활성화에 맡긴다 — 취소하면 cursor 항목이 대신 실행된다.
    else if (event.key === 'Enter' && event.target === input) {
      event.preventDefault();
      runRow(cursor);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      if (!goBack()) closePalette();
    } else if (event.key === 'Backspace' && !input.value) {
      if (goBack()) event.preventDefault();
    }
  });

  overlay.addEventListener('click', event => {
    if (event.target === overlay) closePalette();
  });
  document.getElementById('cmdk-close').addEventListener('click', closePalette);
  document.getElementById('cmdk-open')?.addEventListener('click', openPalette);

  // 자기 Esc 는 "뒤로 한 단계" 의미가 있어 직접 처리한다 — 공통 모듈에는 트랩만 맡긴다.
  registerModal('cmdk', closePalette, {
    ownsEscape: true,
    initialFocus: '#cmdk-input',
  });

  // 핸들러가 metaKey|ctrlKey 를 다 받으므로 표기도 플랫폼에 맞춘다.
  const shortcutHint = document.getElementById('cmdk-kbd');
  if (shortcutHint) {
    const platform =
      navigator.userAgentData?.platform || navigator.platform || '';
    if (/mac/i.test(platform)) shortcutHint.textContent = '⌘K';
  }

  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      isOpen() ? closePalette() : openPalette();
    }
  });
})();
