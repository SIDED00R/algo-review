const themeButton = document.getElementById('theme-toggle');
const themeIconUse = themeButton.querySelector('use');

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  themeIconUse.setAttribute('href', theme === 'light' ? '#i-sun' : '#i-moon');
  themeButton.setAttribute('aria-pressed', String(theme === 'light'));
}

// data-theme 은 index.html <head> 인라인 스크립트가 페인트 전에 확정한다.
// 여기서는 그 값에 아이콘·aria 만 맞춘다.
applyTheme(document.documentElement.getAttribute('data-theme') || 'dark');

themeButton.addEventListener('click', () => {
  const nextTheme =
    document.documentElement.getAttribute('data-theme') === 'light'
      ? 'dark'
      : 'light';
  applyTheme(nextTheme);
  try {
    localStorage.setItem('theme', nextTheme);
  } catch (e) {
    /* 저장소 차단 */
  }
});
