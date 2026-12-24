const codeforcesImportButton = document.getElementById('codeforces-import-btn');
codeforcesImportButton.dataset.label = '가져오기';
codeforcesImportButton.dataset.loadingLabel = '가져오는 중...';

// 입력 칸을 요청 본문으로 읽는다. 빈 칸은 null 로 보낸다.
function readCodeforcesImportRequest() {
  const githubRepository = document
    .getElementById('codeforces-github-repository')
    .value.trim();
  const githubToken = document
    .getElementById('codeforces-github-token')
    .value.trim();
  return {
    handle: document.getElementById('codeforces-handle').value.trim(),
    count: Number(document.getElementById('codeforces-count').value),
    api_key: document.getElementById('codeforces-api-key').value.trim() || null,
    api_secret:
      document.getElementById('codeforces-api-secret').value.trim() || null,
    github_repository: githubRepository || null,
    github_token: githubToken || null,
    is_automatic: document.getElementById('codeforces-automatic').checked,
  };
}

function buildCodeforcesImportResultHtml(data) {
  const sourceText = data.has_source
    ? ''
    : ' 코드는 가져오지 못했습니다. API 키를 넣으면 코드까지 가져옵니다.';
  return `
      <div class="alert alert-ok">
        ${buildImportCountText(data)}${sourceText}${buildGithubPushText(data, 'Codeforces')}
      </div>`;
}

async function importFromCodeforces() {
  const request = readCodeforcesImportRequest();
  const result = document.getElementById('codeforces-import-result');

  if (!request.handle) {
    showError(result, 'Codeforces 핸들을 먼저 적어 주세요.');
    return;
  }

  setLoading(codeforcesImportButton, true);
  result.innerHTML =
    '<div class="alert"><span class="spinner"></span> 제출 기록을 읽고 있습니다.</div>';

  let data;
  try {
    data = await postJson(
      '/api/import-codeforces',
      request,
      '가져오지 못했습니다.'
    );
  } catch (e) {
    showError(result, e.message);
    return;
  } finally {
    setLoading(codeforcesImportButton, false);
  }
  result.innerHTML = buildCodeforcesImportResultHtml(data);
  loadImportSources();
  loadImportedHistory();
}

codeforcesImportButton.addEventListener('click', importFromCodeforces);
