// 가져오기 카드의 상태 — 사이트마다 가져온 문제 수와, 하루 한 번 자동으로 가져올 계정.
// 자동 가져오기는 스위치를 켜고 '가져오기'를 눌러야 등록되고, 등록된 스위치를 끄면 바로 해제된다.
const AUTOMATIC_IMPORT_INPUTS = {
  boj: {switchId: 'github-automatic', accountId: 'github-repository'},
  codeforces: {
    switchId: 'codeforces-automatic',
    accountId: 'codeforces-handle',
  },
  leetcode: {switchId: 'leetcode-automatic', accountId: 'leetcode-username'},
};
// 자동 가져오기에 등록된 플랫폼.
const automaticImportPlatforms = new Set();

function loadImportSources() {
  loadAutomaticImports();
  Object.keys(AUTOMATIC_IMPORT_INPUTS).forEach(loadImportSummary);
}

async function loadImportSummary(platform) {
  const element = document.querySelector(`[data-import-summary="${platform}"]`);
  let data;
  try {
    data = await fetchJsonOk(
      `/api/solved-history?${buildListQuery({platform, per_page: 1})}`,
      undefined,
      '가져온 문제 수를 읽지 못했습니다.'
    );
  } catch (e) {
    element.textContent = e.message;
    return;
  }
  const {total: totalCount, problems} = data;
  element.textContent = totalCount
    ? `${totalCount.toLocaleString()}문제, 마지막 ${formatLocalDate(problems[0].imported_at)}`
    : '아직 가져온 문제가 없습니다';
}

/** 가져온 결과 한 문장. 세 사이트의 응답이 같은 개수 필드를 갖는다. */
function buildImportCountText(data) {
  return `${data.found_count}개를 찾아 ${data.imported_count}개를 새로 저장했습니다. ${data.skipped_count}개는 이미 있습니다.`;
}

/** 가져온 풀이를 GitHub 에 올렸을 때 덧붙이는 문장. 올리지 않았으면 비어 있다. */
function buildGithubPushText(data, folder) {
  return data.github_pushed_count > 0
    ? ` ${escapeHtml(data.github_repository)}의 ${folder} 폴더에 ${data.github_pushed_count}개를 올렸습니다.`
    : '';
}

async function loadAutomaticImports() {
  const container = document.getElementById('import-sources');
  let sources;
  try {
    ({sources} = await fetchJsonOk(
      '/api/import-sources',
      undefined,
      '자동으로 가져올 계정을 불러오지 못했습니다.'
    ));
  } catch (e) {
    showError(container, e.message);
    return;
  }
  showAutomaticImports(sources);
  renderImportErrors(container, sources);
}

/** 등록된 계정을 카드의 스위치와 입력칸에 보인다. 사용자가 이미 적은 계정은 덮지 않는다. */
function showAutomaticImports(sources) {
  for (const [platform, inputs] of Object.entries(AUTOMATIC_IMPORT_INPUTS)) {
    const source = sources.find(item => item.platform === platform);
    const switchInput = document.getElementById(inputs.switchId);
    if (!source) {
      // 등록이 풀린 사이트만 끈다. 아직 등록하지 않은 스위치는 사용자가 켜 둔 대로 둔다.
      if (automaticImportPlatforms.delete(platform)) {
        switchInput.checked = false;
      }
      continue;
    }
    switchInput.checked = true;
    automaticImportPlatforms.add(platform);
    const accountInput = document.getElementById(inputs.accountId);
    if (!accountInput.value.trim()) accountInput.value = source.account;
  }
}

/** 자동 가져오기가 실패한 계정만 알린다. */
function renderImportErrors(container, sources) {
  const failed = sources.filter(source => source.last_error);
  container.classList.toggle('hidden', !failed.length);
  container.innerHTML = failed
    .map(
      source => `
      <div class="alert alert-error">${escapeHtml(getPlatformLabel(source.platform))} 자동 가져오기 실패
        (${escapeHtml(formatLocalDateTime(source.attempted_at))}): ${escapeHtml(source.last_error)}</div>`
    )
    .join('');
}

async function stopAutomaticImport(platform, switchInput) {
  switchInput.disabled = true;
  try {
    await fetchJsonOk(
      `/api/import-sources/${encodeURIComponent(platform)}`,
      {method: 'DELETE'},
      '자동 가져오기를 끄지 못했습니다.'
    );
  } catch (e) {
    switchInput.checked = true;
    alert(e.message);
    return;
  } finally {
    switchInput.disabled = false;
  }
  loadAutomaticImports();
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
    // 화면을 여는 데 필요한 일이 아니다. 계정별 실패 이유는 가져오기 화면에 남는다.
    return;
  }
  if (!results.length) return;
  refreshHome();
  if (document.getElementById('tab-import').classList.contains('active')) {
    loadImportSources();
    refreshImportList();
  }
}

for (const [platform, inputs] of Object.entries(AUTOMATIC_IMPORT_INPUTS)) {
  const switchInput = document.getElementById(inputs.switchId);
  switchInput.addEventListener('change', () => {
    if (!switchInput.checked && automaticImportPlatforms.has(platform)) {
      stopAutomaticImport(platform, switchInput);
    }
  });
}
window.addEventListener('load', runAutomaticImports);
