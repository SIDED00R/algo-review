// 찾기 창 — 문제, 태그, 내 기록, 화면을 한 입력칸에서 찾는다. 메뉴의 찾기 칸, `/`, Ctrl(⌘)+K 로 연다.
// 내부 이름이 많아 IIFE 로 감싼다(최상위 const 이름이 다른 파일과 겹치면 나중에 읽은 파일이 통째로 실행되지 않는다).
(function () {
  const RECORD_SCOPE = 'record';
  const SCOPES = [
    {key: '', label: '전체'},
    ...APPLICATION_METADATA.platforms.map(({id, label}) => ({key: id, label})),
    {key: RECORD_SCOPE, label: '내 기록'},
  ];
  // 전체에서는 묶음마다 조금씩, 하나를 고르면 그것만 길게 보인다.
  const MIXED_PROBLEM_LIMIT = 7;
  const MIXED_RECORD_LIMIT = 3;
  const MIXED_TAG_LIMIT = 3;
  const SCOPED_LIMIT = 30;

  const overlay = document.getElementById('finder-window');
  const input = document.getElementById('finder-input');
  const list = document.getElementById('finder-list');
  const notice = document.getElementById('finder-notice');

  let scope = '';
  let items = []; // 고를 수 있는 줄 [{html, run}]
  let cursor = 0;
  // 세대 토큰 — 늦게 온 응답이 새로 친 말의 결과를 덮지 않게 한다.
  let finderToken = 0;
  // 응답을 기다리는 중인지, 그동안 Enter 를 눌렀는지. 옛 결과의 첫 줄을 여는 대신 새 결과를 기다린다.
  let isWaiting = false;
  let isEnterPending = false;

  const isOpen = () => !overlay.classList.contains('hidden');

  // ── 줄 ──

  function buildItemHtml({markHtml, title, note = '', sideHtml = ''}) {
    return `${markHtml}
      <span class="finder-item-main">
        <span class="finder-item-title">${escapeHtml(title)}</span>
        <span class="finder-item-note">${escapeHtml(note)}</span>
      </span>
      <span class="finder-item-side">${sideHtml}</span>`;
  }

  function buildProblemItem(problem) {
    const doneHtml = problem.is_solved ? '<span class="tag">풂</span>' : '';
    return {
      html: buildItemHtml({
        markHtml: buildHexagonHtml(problem.platform, problem, 'hexagon-sm'),
        title: problem.title,
        note: getProblemName(problem),
        sideHtml: problem.efficiency
          ? buildEfficiencyHtml(problem.efficiency, 'efficiency-label')
          : doneHtml,
      }),
      run: () =>
        openFoundProblem(
          problem.platform,
          problem.problem_reference,
          problem.title,
          problem.tier_name
        ),
    };
  }

  function buildRecordItem(problem) {
    return {
      html: buildItemHtml({
        markHtml: buildHexagonHtml(problem.platform, problem, 'hexagon-sm'),
        title: problem.title,
        note: `${getProblemName(problem)}, ${formatLocalDate(problem.last_submitted)}`,
        sideHtml: buildEfficiencyHtml(
          problem.last_efficiency,
          'efficiency-label'
        ),
      }),
      run: () => {
        closeOpenModals();
        // 닫힌 창의 포커스 복원(마이크로태스크)이 끝난 뒤에 연다.
        queueMicrotask(() =>
          openReviewModal(problem.platform, problem.problem_reference)
        );
      },
    };
  }

  function buildActionItem(icon, title, note, run) {
    return {
      html: buildItemHtml({markHtml: buildIconHtml(icon), title, note}),
      run,
    };
  }

  function openFoundProblem(platform, reference, title, tierName) {
    // 찾기 창은 문제 풀이 창 위에서도 열린다. 열린 풀이 창을 닫아 쓰던 코드를 저장한 뒤 새 문제를 연다.
    closeOpenModals();
    queueMicrotask(() =>
      openProblemModal(platform, reference, title, tierName)
    );
  }

  // ── 묶음 ──

  const buildGroup = (label, groupItems) => ({label, items: groupItems});

  async function findProblems(query, platform) {
    const limit = platform ? SCOPED_LIMIT : MIXED_PROBLEM_LIMIT;
    const {problems, total: totalCount} = await fetchJsonOk(
      `/api/problems?${buildListQuery({query, platform, per_page: limit})}`,
      undefined,
      '문제를 찾지 못했습니다.'
    );
    const found = problems.map(buildProblemItem);
    if (totalCount > problems.length) {
      found.push(
        buildActionItem(
          'problem',
          `${totalCount.toLocaleString()}문제 모두 보기`,
          '문제 화면에서 조건을 더 고를 수 있습니다',
          () => openProblemsTab({query, platform})
        )
      );
    }
    return buildGroup('문제', [
      ...found,
      ...buildLookupItems(query, platform, problems),
    ]);
  }

  /** 번호나 주소를 쳤는데 목록에 없으면 그 사이트에서 바로 찾는 줄을 보인다 — 어제 올라온 문제, 유료 문제. */
  function buildLookupItems(query, platform, problems) {
    const reference = query.trim();
    return APPLICATION_METADATA.platforms
      .filter(
        ({id}) =>
          (!platform || platform === id) &&
          getPlatformSpecification(id).referencePattern.test(reference) &&
          !problems.some(
            problem =>
              problem.platform === id &&
              [problem.problem_reference, problem.problem_id].some(
                value => String(value).toLowerCase() === reference.toLowerCase()
              )
          )
      )
      .map(({id, label}) =>
        buildActionItem(
          'external',
          `${label} ${reference}`,
          '사이트에서 찾아 열기',
          () => openByReference(id, reference)
        )
      );
  }

  async function openByReference(platform, reference) {
    const token = ++finderToken;
    isWaiting = false;
    isEnterPending = false;
    showNotice('문제를 찾는 중...');
    let problem;
    try {
      problem = await lookupProblem(platform, reference);
    } catch (e) {
      if (token === finderToken) showNotice(e.message);
      return;
    }
    if (token !== finderToken) return;
    openFoundProblem(
      problem.platform,
      problem.problem_reference,
      problem.title,
      problem.tier_name
    );
  }

  async function findRecords(query) {
    const {problems, total: totalCount} = await fetchJsonOk(
      `/api/reviews/grouped?${buildListQuery({
        query,
        per_page: scope === RECORD_SCOPE ? SCOPED_LIMIT : MIXED_RECORD_LIMIT,
      })}`,
      undefined,
      '기록을 찾지 못했습니다.'
    );
    const found = problems.map(buildRecordItem);
    if (totalCount > problems.length) {
      found.push(
        buildActionItem(
          'history',
          `${totalCount.toLocaleString()}문제 모두 보기`,
          '기록 화면에서 조건을 더 고를 수 있습니다',
          () => openHistoryTab({query})
        )
      );
    }
    return buildGroup('내 기록', found);
  }

  const matchesQuery = (label, query) =>
    label
      .toLowerCase()
      .replace(/\s/g, '')
      .includes(query.toLowerCase().replace(/\s/g, ''));

  function findTags(query) {
    const tags = scope
      ? APPLICATION_METADATA.recommend_tags[scope]
      : APPLICATION_METADATA.problem_tags;
    return buildGroup(
      '태그',
      tags
        .filter(({label}) => matchesQuery(label, query))
        .slice(0, MIXED_TAG_LIMIT)
        .map(({value, label}) =>
          buildActionItem('tag', label, '이 태그의 문제 모아 보기', () =>
            openProblemsTab({platform: scope, tag: value})
          )
        )
    );
  }

  function findScreens(query) {
    const isDark =
      document.documentElement.getAttribute('data-theme') === 'dark';
    const screens = [
      ...[...document.querySelectorAll('#main-nav [data-tab]')].map(button => ({
        icon: button.querySelector('use').getAttribute('href').slice(3),
        name: button.title,
        run: () => activateTab(button.dataset.tab),
      })),
      {
        icon: isDark ? 'sun' : 'moon',
        name: isDark ? '밝은 화면으로 바꾸기' : '어두운 화면으로 바꾸기',
        run: () => {
          closeFinder();
          toggleTheme();
        },
      },
    ];
    return buildGroup(
      '화면',
      screens
        .filter(({name}) => matchesQuery(name, query))
        .map(({icon, name, run}) => buildActionItem(icon, name, '', run))
    );
  }

  /** 지금 입력과 고른 곳에서 찾을 묶음들. 아무것도 치지 않은 전체 탭은 화면 목록만 보인다. */
  function findGroups(query) {
    if (scope === RECORD_SCOPE) return Promise.all([findRecords(query)]);
    if (scope) {
      return Promise.all([
        findProblems(query, scope),
        ...(query ? [findTags(query)] : []),
      ]);
    }
    if (!query) return Promise.all([findScreens('')]);
    // 화면은 몇 개뿐이라 이름이 맞으면 찾던 것일 때가 많다. 문제 아래에 두면 묻힌다.
    return Promise.all([
      findScreens(query),
      findProblems(query, ''),
      findTags(query),
      findRecords(query),
    ]);
  }

  // ── 그리기 ──

  function showNotice(message) {
    notice.textContent = message;
    notice.classList.toggle('hidden', !message);
  }

  function renderGroups(groups) {
    const filled = groups.filter(group => group.items.length);
    items = filled.flatMap(group => group.items);
    let index = 0;
    list.innerHTML = filled
      .map(
        group => `
        <li class="finder-group" role="presentation">${group.label}</li>
        ${group.items
          .map(
            item =>
              `<li class="finder-item" role="option" id="finder-option-${index}" data-index="${index++}">${item.html}</li>`
          )
          .join('')}`
      )
      .join('');
    list.scrollTop = 0;
    showNotice(items.length ? '' : '찾은 것이 없습니다.');
    moveCursor(0);
  }

  function moveCursor(index) {
    cursor = Math.max(0, Math.min(index, items.length - 1));
    list.querySelectorAll('.finder-item').forEach((row, i) => {
      row.classList.toggle('active', i === cursor);
      row.setAttribute('aria-selected', String(i === cursor));
    });
    const row = document.getElementById(`finder-option-${cursor}`);
    row?.scrollIntoView({block: 'nearest'});
    if (row) input.setAttribute('aria-activedescendant', row.id);
    else input.removeAttribute('aria-activedescendant');
  }

  async function search() {
    const token = ++finderToken;
    isWaiting = true;
    let groups = [];
    let errorMessage = '';
    try {
      groups = await findGroups(input.value.trim());
    } catch (e) {
      errorMessage = e.message;
    }
    if (token !== finderToken) return;
    isWaiting = false;
    renderGroups(groups);
    if (errorMessage) showNotice(errorMessage);
    if (isEnterPending) {
      isEnterPending = false;
      items[0]?.run();
    }
  }

  const scheduleSearch = debounce(() => {
    if (isOpen()) search();
  }, 150);

  // ── 열고 닫기 ──

  const scopeButtons = SCOPES.map(({key, label}) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tab';
    button.textContent = label;
    button.addEventListener('click', () => {
      setScope(key);
      input.focus();
      isEnterPending = false;
      search();
    });
    return button;
  });
  document.getElementById('finder-scopes').replaceChildren(...scopeButtons);

  function setScope(key) {
    scope = key;
    markActiveButton(
      scopeButtons,
      scopeButtons[SCOPES.findIndex(item => item.key === key)]
    );
  }

  function openFinder() {
    closeNavigation();
    overlay.classList.remove('hidden');
    input.value = '';
    isEnterPending = false;
    setScope('');
    search();
  }

  function closeFinder() {
    finderToken++;
    isWaiting = false;
    isEnterPending = false;
    overlay.classList.add('hidden');
  }

  input.addEventListener('input', () => {
    // 검색을 미루는 동안 온 앞 검색의 응답을 버린다.
    finderToken++;
    isWaiting = true;
    isEnterPending = false;
    scheduleSearch();
  });
  input.addEventListener('keydown', event => {
    // 한글을 조합하는 중의 Enter 는 글자를 확정하는 키다.
    if (event.isComposing) return;
    if (event.key === 'ArrowDown') moveCursor(cursor + 1);
    else if (event.key === 'ArrowUp') moveCursor(cursor - 1);
    else if (event.key === 'Enter') {
      if (isWaiting) isEnterPending = true;
      else items[cursor]?.run();
    } else return;
    event.preventDefault();
  });
  // 줄을 눌러도 포커스는 입력칸에 남긴다 — 고른 줄은 aria-activedescendant 로 알린다.
  list.addEventListener('mousedown', event => event.preventDefault());
  list.addEventListener('click', event => {
    const row = event.target.closest('.finder-item');
    if (row) items[Number(row.dataset.index)].run();
  });
  list.addEventListener('pointermove', event => {
    const row = event.target.closest('.finder-item');
    if (row && Number(row.dataset.index) !== cursor) {
      moveCursor(Number(row.dataset.index));
    }
  });

  overlay.addEventListener('click', event => {
    if (event.target === overlay) closeFinder();
  });
  document
    .getElementById('finder-close')
    .addEventListener('click', closeFinder);
  document
    .querySelectorAll('[data-open-finder]')
    .forEach(button => button.addEventListener('click', openFinder));
  registerModal('finder-window', closeFinder, {initialFocus: '#finder-input'});

  const isTyping = target =>
    target.closest('input, textarea, select, [contenteditable="true"]');

  document.addEventListener('keydown', event => {
    const isShortcut =
      (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k';
    const isSlash =
      event.key === '/' &&
      !event.ctrlKey &&
      !event.metaKey &&
      !event.altKey &&
      !isTyping(event.target);
    if (!isShortcut && !isSlash) return;
    event.preventDefault();
    if (!isOpen()) openFinder();
    else if (isShortcut) closeFinder();
  });
})();
