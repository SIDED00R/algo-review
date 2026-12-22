// 밝은 화면과 어두운 화면 — 메뉴의 버튼은 누르면 바뀔 쪽의 이름과 아이콘을 보인다.
const themeButton = document.getElementById('theme-toggle');

function applyTheme(theme) {
  const isDark = theme === 'dark';
  const nextLabel = isDark ? '밝게' : '어둡게';
  document.documentElement.setAttribute('data-theme', theme);
  themeButton
    .querySelector('use')
    .setAttribute('href', isDark ? '#i-sun' : '#i-moon');
  document.getElementById('theme-label').textContent = nextLabel;
  themeButton.title = nextLabel;
  themeButton.setAttribute('aria-label', `화면 ${nextLabel}`);
}

function toggleTheme() {
  const theme = document.documentElement.getAttribute('data-theme');
  const nextTheme = theme === 'dark' ? 'light' : 'dark';
  applyTheme(nextTheme);
  try {
    localStorage.setItem('theme', nextTheme);
  } catch (e) {
    /* 저장소 차단 */
  }
}

// data-theme 은 index.html <head> 인라인 스크립트가 페인트 전에 확정한다. 여기서는 버튼만 맞춘다.
applyTheme(document.documentElement.getAttribute('data-theme'));
themeButton.addEventListener('click', toggleTheme);
