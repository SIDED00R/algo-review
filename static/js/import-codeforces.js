const codeforcesImportButton = document.getElementById('cf-import-btn');
codeforcesImportButton.dataset.label = 'Codeforces에서 가져오기';
codeforcesImportButton.dataset.loadingLabel = '가져오는 중...';

// 입력 칸을 요청 본문으로 읽는다. 빈 칸은 null 로 보낸다.
function readCodeforcesImportRequest() {
  const githubRepository = (
    document.getElementById('cf-gh-repo')?.value || ''
  ).trim();
  const githubToken = (
    document.getElementById('cf-gh-token')?.value || ''
  ).trim();
  return {
    handle: document.getElementById('cf-handle').value.trim(),
    count: Number(document.getElementById('cf-count').value),
    api_key: document.getElementById('cf-api-key').value.trim() || null,
    api_secret: document.getElementById('cf-api-secret').value.trim() || null,
    github_repository: githubRepository || null,
    github_token: githubToken || null,
    is_automatic: document.getElementById('cf-automatic').checked,
  };
}

function buildCodeforcesImportResultHtml(data) {
  const sourceNoticeHtml = data.has_source
    ? '<br><span class="hint">소스 코드 포함 항목이 있어 AI 리뷰까지 바로 이어갈 수 있습니다.</span>'
    : '<br><span class="hint">현재는 코드 없이 기록만 가져왔습니다. API Key/Secret을 넣으면 본인 계정 소스 코드도 함께 가져올 수 있습니다.</span>';

  const githubNoticeHtml =
    data.github_pushed > 0
      ? `<br><span class="hint-ok">GitHub <b>${escapeHtml(data.github_repository)}</b>에 <b>${data.github_pushed}</b>개 push 완료 (Codeforces/ 폴더)</span>`
      : '';

  return `
      <div class="alert alert-ok">
        완료! <b>${escapeHtml(data.handle)}</b>의 Codeforces 기록 <b>${data.total_found}</b>개 확인 →
        <b>${data.imported}</b>개 새로 저장, <b>${data.skipped}</b>개 이미 있음
        ${sourceNoticeHtml}${githubNoticeHtml}
      </div>`;
}

async function importFromCodeforces() {
  const request = readCodeforcesImportRequest();
  const result = document.getElementById('cf-import-result');

  if (!request.handle) {
    showError(result, 'Codeforces handle을 입력하세요.');
    return;
  }

  setLoading(codeforcesImportButton, true);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> Codeforces 제출 기록을 가져오는 중입니다...</div>';

  try {
    const data = await fetchJsonOk(
      '/api/import-codeforces',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(request),
      },
      '가져오기 실패'
    );
    result.innerHTML = buildCodeforcesImportResultHtml(data);
    loadImportSources();
    loadImportedHistory();
  } catch (e) {
    showError(result, e.message);
  } finally {
    setLoading(codeforcesImportButton, false);
  }
}

codeforcesImportButton.addEventListener('click', importFromCodeforces);
