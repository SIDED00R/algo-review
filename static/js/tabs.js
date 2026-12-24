// 왼쪽 메뉴와 화면 전환 — 고른 화면을 주소(#이름)에 남기고, 그 화면의 내용을 부른다.
const DEFAULT_TAB = 'home';
const sidebar = document.getElementById('main-sidebar');
const menuToggle = document.getElementById('menu-toggle');
const tabButtons = [...document.querySelectorAll('#main-nav [data-tab]')];

/** 주소의 #화면이름. 없거나 모르는 이름이면 기본 화면이다. */
function getTabFromAddress() {
  const name = location.hash.slice(1);
  return tabButtons.some(button => button.dataset.tab === name)
    ? name
    : DEFAULT_TAB;
}

// 화면 전환은 여기 한 곳에만 둔다 — 다른 모듈이 같은 클래스 토글을
// 따로 가지면 화면별 불러오기와 서랍 닫기, 주소 기록을 건너뛴다.
function activateTab(name) {
  // 풀이 창은 메뉴를 가리지 않아 창을 둔 채 메뉴를 누를 수 있다. 닫으면서 코드를 임시 저장한다.
  closeOpenModals();
  if (getTabFromAddress() !== name) {
    window.history.pushState(null, '', `#${name}`);
    // 긴 목록을 내려 본 채 옮기면 새 화면의 중간부터 보인다.
    window.scrollTo(0, 0);
  }
  showTab(name);
  loadTab(name);
}

function showTab(name) {
  tabButtons.forEach(button => {
    const isActive = button.dataset.tab === name;
    button.classList.toggle('active', isActive);
    button.setAttribute('aria-selected', String(isActive));
    // 활성 탭만 탭 순서에 둔다. ARIA tabs 패턴에서 Tab 은 목록을 통과하고 목록 안 이동은 화살표 키가 맡는다.
    button.setAttribute('tabindex', isActive ? '0' : '-1');
  });
  document.querySelectorAll('.tab-content').forEach(section => {
    const isActive = section.id === `tab-${name}`;
    section.classList.toggle('active', isActive);
    section.classList.toggle('hidden', !isActive);
  });
  closeNavigation();
  syncWorkingLayout();
}

/** 코드를 쓰는 화면(코드 리뷰, 문제 풀이 창)에서는 메뉴를 아이콘만 남기고 접는다. */
function syncWorkingLayout() {
  const isWorking =
    document.getElementById('tab-review').classList.contains('active') ||
    !document.getElementById('problem-modal').classList.contains('hidden');
  document.body.classList.toggle('is-working', isWorking);
}

function loadTab(name) {
  if (name === 'home') loadHome();
  if (name === 'problems') loadProblems();
  if (name === 'recommend') loadRecommendations();
  // CodeMirror 는 숨은 채 만들어지면 크기를 0 으로 잰다 — 보인 뒤에 다시 재게 한다.
  if (name === 'review') window.codeMirrorEditors?.['code-input']?.refresh();
  if (name === 'history') loadHistory();
  if (name === 'import') {
    loadImportSources();
    loadImportedHistory();
  }
  if (name === 'stats') loadStatistics();
  if (name === 'report') loadReports();
}

tabButtons.forEach(button => {
  button.addEventListener('click', () => activateTab(button.dataset.tab));
});

document.getElementById('main-nav').addEventListener('keydown', event => {
  const stepByKey = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1};
  const currentIndex = tabButtons.indexOf(document.activeElement);
  if (currentIndex === -1) return;

  let nextIndex = null;
  if (event.key in stepByKey) {
    nextIndex =
      (currentIndex + stepByKey[event.key] + tabButtons.length) %
      tabButtons.length;
  } else if (event.key === 'Home') nextIndex = 0;
  else if (event.key === 'End') nextIndex = tabButtons.length - 1;
  if (nextIndex === null) return;

  event.preventDefault();
  activateTab(tabButtons[nextIndex].dataset.tab);
  tabButtons[nextIndex].focus();
});

// ── 좁은 화면의 서랍 ──
function setNavigationOpen(isOpen) {
  sidebar.classList.toggle('is-open', isOpen);
  menuToggle.setAttribute('aria-expanded', String(isOpen));
}

/** 서랍을 닫고 포커스를 메뉴 버튼으로 옮긴다. 열려 있지 않으면 아무것도 하지 않는다. */
function closeNavigation() {
  if (!sidebar.classList.contains('is-open')) return;
  setNavigationOpen(false);
  menuToggle.focus();
}

menuToggle.addEventListener('click', () => {
  setNavigationOpen(true);
  tabButtons.find(button => button.classList.contains('active')).focus();
});
document
  .getElementById('sidebar-backdrop')
  .addEventListener('click', closeNavigation);
sidebar.addEventListener('keydown', event => {
  if (event.key === 'Escape') closeNavigation();
});

document.querySelectorAll('.brand').forEach(button => {
  button.addEventListener('click', () => activateTab(DEFAULT_TAB));
});

// 뒤로·앞으로 가기와 주소창에서 #화면이름을 고친 경우다.
window.addEventListener('popstate', () => activateTab(getTabFromAddress()));

// 첫 화면 — 보이는 화면은 바로 바꾸고, 내용은 뒤에 읽는 스크립트와 defer 라이브러리(Chart)가 준비된 뒤에 부른다.
showTab(getTabFromAddress());
document.addEventListener('DOMContentLoaded', () =>
  loadTab(getTabFromAddress())
);
