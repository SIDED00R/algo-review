// 여러 화면이 함께 쓰는 컨트롤 동작 — 아이콘, 고른 버튼 켜기, 버튼 로딩 상태, 오류 안내, 페이지 버튼, 버튼처럼 쓰는 행,
// 입력 디바운스, 난이도 필터 맞추기, CSS 길이 읽기.

/** icons.svg 의 아이콘 하나. name 은 그 파일의 symbol id 에서 `i-` 를 뺀 이름이다. */
function buildIconHtml(name) {
  return `<svg class="icon" aria-hidden="true"><use href="#i-${name}" /></svg>`;
}

/** 탭 버튼들 가운데 고른 것 하나만 켠다. */
function markActiveButton(buttons, activeButton) {
  buttons.forEach(button => {
    const isActive = button === activeButton;
    button.classList.toggle('active', isActive);
    button.setAttribute('aria-pressed', String(isActive));
  });
}

/** 버튼을 막고 진행 문구를 보이거나 되돌린다. 버튼에 data-label 이 있어야 한다.
 *  진행 문구는 data-loading-label 이고 없으면 '처리 중...'이다. */
function setLoading(button, isLoading) {
  button.disabled = isLoading;
  if (isLoading) {
    button.innerHTML = `<span class="spinner spinner-sm"></span> ${escapeHtml(button.dataset.loadingLabel || '처리 중...')}`;
  } else {
    // dataset.label 은 평문이라 textContent 로 되돌린다.
    button.textContent = button.dataset.label;
  }
}

function showError(container, message) {
  // 먼저 보이게 한 뒤 내용을 넣는다 — display:none 중의 변경은 aria-live 가 읽지 않는다.
  container.classList.remove('hidden');
  container.innerHTML = `<div class="alert alert-error">${escapeHtml(message)}</div>`;
}

/** 페이지 버튼 목록을 그린다.
 *  @param {HTMLElement} pager  버튼을 담을 컨테이너
 *  @param {number} page        현재 페이지(1부터)
 *  @param {number} pageCount   전체 페이지 수
 *  @param {function(number)} goToPage  페이지 번호를 받는 이동 콜백 */
function renderPager(pager, page, pageCount, goToPage) {
  if (!pager) return;
  // innerHTML 교체는 포커스를 <body> 로 떨어뜨린다 — 키보드로 페이지를 넘기던 사용자가
  // 매번 다시 Tab 을 눌러야 한다. 교체 전 포커스가 페이저 안에 있었는지 기록해 둔다.
  const hadFocus = pager.contains(document.activeElement);
  if (pageCount <= 1) {
    pager.innerHTML = '';
    return;
  }

  let html = `<button class="page-btn" ${page === 1 ? 'disabled' : ''} data-page="${page - 1}">‹</button>`;
  let start = Math.max(1, page - 3);
  const end = Math.min(pageCount, start + 6);
  if (end - start < 6) start = Math.max(1, end - 6);

  if (start > 1) {
    html += `<button class="page-btn" data-page="1">1</button>${start > 2 ? '<span class="page-ellipsis">…</span>' : ''}`;
  }
  for (let i = start; i <= end; i++) {
    html += `<button class="page-btn ${i === page ? 'active' : ''}" data-page="${i}">${i}</button>`;
  }
  if (end < pageCount) {
    html += `${end < pageCount - 1 ? '<span class="page-ellipsis">…</span>' : ''}<button class="page-btn" data-page="${pageCount}">${pageCount}</button>`;
  }
  html += `<button class="page-btn" ${page === pageCount ? 'disabled' : ''} data-page="${page + 1}">›</button>`;
  pager.innerHTML = html;
  if (hadFocus) pager.querySelector('.page-btn.active')?.focus();

  pager.querySelectorAll('.page-btn:not([disabled])').forEach(button => {
    button.addEventListener('click', () =>
      goToPage(Number(button.dataset.page))
    );
  });
}

/** div 를 버튼처럼 쓰는 곳에 role·tabindex·키보드 핸들러를 함께 건다. */
function makeRowActivatable(element, activate) {
  element.setAttribute('role', 'button');
  element.setAttribute('tabindex', '0');

  // 행 안의 링크·버튼은 자기 동작을 한다.
  const isFromChildControl = event =>
    event.target !== element && event.target.closest('a, button');

  element.addEventListener('click', event => {
    if (isFromChildControl(event)) return;
    activate(event);
  });
  element.addEventListener('keydown', event => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    if (isFromChildControl(event)) return;
    event.preventDefault();
    activate(event);
  });
}

/** 입력이 멈춘 뒤 한 번만 실행한다. */
function debounce(callback, delayMilliseconds = 250) {
  let timer = null;
  return (...callArguments) => {
    clearTimeout(timer);
    timer = setTimeout(() => callback(...callArguments), delayMilliseconds);
  };
}

/** 사이트와 난이도 선택칸을 맞춘다. 백준이 아닌 값을 고르면 난이도를 풀고, 난이도를 고르면 사이트를 백준으로 바꾼다. */
function linkTierFilter(platformSelect, tierSelect) {
  platformSelect.addEventListener('change', () => {
    if (platformSelect.value !== 'boj') tierSelect.value = '';
  });
  tierSelect.addEventListener('change', () => {
    if (tierSelect.value) platformSelect.value = 'boj';
  });
}

/** 요소에서 본 CSS 길이 토큰(px)을 숫자로. 토큰은 tokens.css 에 px 로 정의돼 있어야 한다. */
function readCssPixels(element, name) {
  return parseFloat(getComputedStyle(element).getPropertyValue(name)) || 0;
}
