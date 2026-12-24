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

/** 저장소 칸을 읽는다. 비었으면 적으라고 알리고 빈 문자열을 준다. */
function readGithubRepository(result) {
  const repository = document.getElementById('github-repository').value.trim();
  if (!repository) showError(result, 'GitHub 저장소를 먼저 적어 주세요.');
  return repository;
}

async function reimportFromGithub(result) {
  // 저장소를 모르면 지우기만 하고 다시 가져오지 못한다.
  if (!readGithubRepository(result)) return;
  // DELETE /api/solved-history 는 플랫폼 구분 없이 전 행을 지운다. 이 버튼은 GitHub 기록만 다시 가져온다.
  if (
    !confirm(
      '가져온 기록을 모두 지우고 GitHub 저장소에서 다시 가져옵니다. ' +
        'Codeforces와 LeetCode에서 가져온 기록도 함께 지워지며, ' +
        '그 기록은 따로 다시 가져와야 합니다. 계속할까요?'
    )
  ) {
    return;
  }
  try {
    // 지우지 못했으면 다시 가져오지 않는다.
    await fetchJsonOk(
      '/api/solved-history',
      {method: 'DELETE'},
      '기록을 지우지 못했습니다.'
    );
  } catch (e) {
    showError(result, e.message);
    return;
  }
  // 지워진 문제가 고른 채로 남으면 표에 줄이 없어 풀 수 없다.
  selectedImportKeys.clear();
  loadImportedHistory();
  githubImportButton.click();
}

async function importFromGithub() {
  const result = document.getElementById('github-import-result');
  const repository = readGithubRepository(result);
  const token = document.getElementById('github-token').value.trim();
  if (!repository) return;

  setLoading(githubImportButton, true);
  result.innerHTML =
    '<div class="alert"><span class="spinner"></span> 저장소의 풀이를 읽고 있습니다.</div>';

  let data;
  try {
    data = await postJson(
      '/api/import-github',
      {
        repository,
        token: token || null,
        is_automatic: document.getElementById('github-automatic').checked,
      },
      '가져오지 못했습니다.'
    );
  } catch (e) {
    showError(result, e.message);
    // 다시 가져오기는 먼저 지우므로, 실패해도 카드의 문제 수가 바뀌어 있다.
    loadImportSources();
    return;
  } finally {
    setLoading(githubImportButton, false);
  }
  result.innerHTML = buildGithubImportResultHtml(data);
  document
    .getElementById('github-reimport-btn')
    .addEventListener('click', () => reimportFromGithub(result));
  loadImportSources();
  loadImportedHistory();
}

githubImportButton.addEventListener('click', importFromGithub);
