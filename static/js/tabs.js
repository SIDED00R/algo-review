// 탭 전환은 여기 한 곳에만 둔다 — 다른 모듈이 같은 클래스 토글을
// 따로 가지면 탭별 lazy loader 와 모바일 메뉴 닫기를 건너뛴다.
function activateTab(name) {
  const tabButton = document.querySelector(`.tab-btn[data-tab="${name}"]`);
  const panel = document.getElementById(`tab-${name}`);
  if (!tabButton || !panel) return;

  document.querySelectorAll('.tab-btn').forEach(button => {
    button.classList.remove('active');
    button.setAttribute('aria-selected', 'false');
    // roving tabindex — 활성 탭만 탭 순서에 둔다. ARIA tabs 패턴에서 Tab 은 탭 목록을
    // 통과하고 목록 안 이동은 화살표 키가 담당한다.
    button.setAttribute('tabindex', '-1');
  });
  document.querySelectorAll('.tab-content').forEach(section => {
    section.classList.remove('active');
    section.classList.add('hidden');
  });

  tabButton.classList.add('active');
  tabButton.setAttribute('aria-selected', 'true');
  tabButton.setAttribute('tabindex', '0');
  panel.classList.remove('hidden');
  panel.classList.add('active');

  if (name === 'history') loadHistory();
  if (name === 'import') loadImportedHistory();
  if (name === 'stats') loadTierChart();
  if (name === 'themes') loadThemes();

  closeNavigation();
}

document.querySelectorAll('.tab-btn').forEach(button => {
  button.addEventListener('click', () => activateTab(button.dataset.tab));
});

// role="tablist" 를 선언했으면 화살표 키 이동이 있어야 한다 — 보조기술 사용자는 그것을
// 기대한다 — 선언만 있고 동작이 없으면 없는 것보다 나쁘다.
document.getElementById('main-nav')?.addEventListener('keydown', event => {
  const stepByKey = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1};
  const tabButtons = [...document.querySelectorAll('.tab-btn')];
  const currentIndex = tabButtons.indexOf(document.activeElement);
  if (currentIndex === -1) return;

  let nextIndex = null;
  if (event.key in stepByKey)
    nextIndex =
      (currentIndex + stepByKey[event.key] + tabButtons.length) %
      tabButtons.length;
  else if (event.key === 'Home') nextIndex = 0;
  else if (event.key === 'End') nextIndex = tabButtons.length - 1;
  if (nextIndex === null) return;

  event.preventDefault();
  activateTab(tabButtons[nextIndex].dataset.tab);
  tabButtons[nextIndex].focus();
});

const menuToggle = document.getElementById('menu-toggle');
const mainNavigation = document.getElementById('main-nav');

function closeNavigation() {
  mainNavigation.classList.remove('open');
  menuToggle.classList.remove('open');
  menuToggle.setAttribute('aria-expanded', 'false');
}

menuToggle.addEventListener('click', () => {
  const isOpen = mainNavigation.classList.toggle('open');
  menuToggle.classList.toggle('open', isOpen);
  menuToggle.setAttribute('aria-expanded', String(isOpen));
});
