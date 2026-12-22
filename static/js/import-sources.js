// 자동 가져오기 — 등록한 계정의 새 기록을 앱을 열 때 하루 한 번 가져온다. 등록은 각 가져오기 폼의 체크박스가 한다.

async function loadImportSources() {
  const container = document.getElementById('import-sources');
  try {
    const data = await fetchJsonOk(
      '/api/import-sources',
      undefined,
      '자동 가져오기 계정을 불러오지 못했습니다.'
    );
    renderImportSources(container, data.sources);
  } catch (e) {
    showError(container, e.message);
  }
}

function buildImportSourceHtml(source) {
  const {label} = getPlatformSpecification(source.platform);
  const errorHtml = source.last_error
    ? `<div class="hint hint-bad">${escapeHtml(source.last_error)}</div>`
    : '';
  return `
      <div class="row row-static">
        <div class="row-main">
          <div class="row-title">${escapeHtml(label)} · ${escapeHtml(source.account)}</div>
          <div class="row-meta">마지막 확인 ${escapeHtml(formatLocalDateTime(source.attempted_at))}</div>
          ${errorHtml}
        </div>
        <button type="button" class="btn-ghost" data-stop-import="${escapeHtml(source.platform)}">끄기</button>
      </div>`;
}

function renderImportSources(container, sources) {
  container.classList.toggle('hidden', sources.length === 0);
  if (!sources.length) return;
  container.innerHTML = `
    <div class="card">
      <h2>자동 가져오기</h2>
      <p class="desc">앱을 열 때 하루에 한 번 아래 계정의 새 기록을 가져옵니다.</p>
      <div>${sources.map(buildImportSourceHtml).join('')}</div>
    </div>`;
  container.querySelectorAll('[data-stop-import]').forEach(button => {
    button.addEventListener('click', () => stopAutomaticImport(button));
  });
}

async function stopAutomaticImport(button) {
  button.disabled = true;
  try {
    await fetchJsonOk(
      `/api/import-sources/${encodeURIComponent(button.dataset.stopImport)}`,
      {method: 'DELETE'},
      '자동 가져오기를 끄지 못했습니다.'
    );
    loadImportSources();
  } catch (e) {
    button.disabled = false;
    alert(e.message);
  }
}

/** 하루가 지난 계정만 서버가 가져온다. 새 기록이 있으면 보고 있는 홈이나 목록을 새로 그린다. */
async function runAutomaticImports() {
  let results;
  try {
    ({results} = await fetchJsonOk(
      '/api/import-sources/run',
      {method: 'POST'},
      ''
    ));
  } catch {
    // 화면을 여는 데 필요한 일이 아니다. 계정별 실패 이유는 가져오기 탭에 남는다.
    return;
  }
  if (!results.length) return;
  refreshHome();
  if (document.getElementById('tab-import').classList.contains('active')) {
    loadImportSources();
    loadImportedHistory();
  }
}

window.addEventListener('load', runAutomaticImports);
