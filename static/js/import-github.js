const githubImportButton = document.getElementById('github-import-btn');
githubImportButton.dataset.label = '가져오기';
githubImportButton.dataset.loadingLabel = '가져오는 중...';

function buildGithubImportResultHtml(data) {
  const failedText = data.failed?.length
    ? ` ${data.failed.length}개는 문제 정보를 찾지 못했습니다.`
    : '';
  return `
      <div class="alert alert-ok">${buildImportCountText(data)}${failedText}</div>
      <button type="button" id="github-reimport-btn" class="btn-ghost is-quiet">
        가져온 기록을 모두 지우고 다시 가져오기
      </button>`;
}

async function reimportFromGithub(result) {
  // DELETE /api/solved-history 는 플랫폼 구분 없이 전 행을 지운다 — 재수입은 GitHub
  // 저장소 경로뿐이라 직접 가져온 기록은 복구 경로가 없다.
  if (
    !confirm(
      '가져온 기록을 모두 지우고 GitHub 저장소에서 다시 가져옵니다. ' +
        'Codeforces와 LeetCode에서 가져온 기록도 함께 지워지며, ' +
        '그 기록은 따로 다시 가져와야 합니다. 계속할까요?'
    )
  )
    return;
  try {
    // 응답을 확인한다 — 확인하지 않으면 DB 정지(503)에서 삭제가 실패해도
    // 그대로 재수입이 진행되어 "전체 삭제" 계약이 조용히 깨진다.
    await fetchJsonOk(
      '/api/solved-history',
      {method: 'DELETE'},
      '기록을 지우지 못했습니다.'
    );
  } catch (e) {
    showError(result, e.message);
    return;
  }
  githubImportButton.click();
}

async function importFromGithub() {
  const repository = document.getElementById('github-repository').value.trim();
  const token = document.getElementById('github-token').value.trim();
  const result = document.getElementById('github-import-result');

  if (!repository) {
    showError(result, 'GitHub 저장소를 먼저 적어 주세요.');
    return;
  }

  setLoading(githubImportButton, true);
  result.innerHTML =
    '<div class="alert"><span class="spinner"></span> 저장소의 풀이를 읽고 있습니다.</div>';

  try {
    const data = await postJson(
      '/api/import-github',
      {
        repository,
        token: token || null,
        is_automatic: document.getElementById('github-automatic').checked,
      },
      '가져오지 못했습니다.'
    );
    result.innerHTML = buildGithubImportResultHtml(data);
    document
      .getElementById('github-reimport-btn')
      .addEventListener('click', () => reimportFromGithub(result));
    loadImportSources();
    loadImportedHistory();
  } catch (e) {
    showError(result, e.message);
  } finally {
    setLoading(githubImportButton, false);
  }
}

githubImportButton.addEventListener('click', importFromGithub);
