const leetcodeImportButton = document.getElementById('leetcode-import-btn');
leetcodeImportButton.dataset.label = '가져오기';
leetcodeImportButton.dataset.loadingLabel = '가져오는 중...';

// 입력 칸을 요청 본문으로 읽는다. 빈 칸은 null 로 보낸다.
function readLeetcodeImportRequest() {
  const githubRepository = document
    .getElementById('leetcode-github-repository')
    .value.trim();
  const githubToken = document
    .getElementById('leetcode-github-token')
    .value.trim();
  return {
    username: document.getElementById('leetcode-username').value.trim(),
    count: Number(document.getElementById('leetcode-count').value),
    session: document.getElementById('leetcode-session').value.trim() || null,
    github_repository: githubRepository || null,
    github_token: githubToken || null,
    is_automatic: document.getElementById('leetcode-automatic').checked,
  };
}

function buildLeetcodeImportResultHtml(data) {
  const sourceText = data.has_source
    ? ''
    : ' 코드는 가져오지 못했습니다. LEETCODE_SESSION 쿠키를 넣으면 코드까지 가져옵니다.';
  return `
      <div class="alert alert-ok">
        ${buildImportCountText(data)}${sourceText}${buildGithubPushText(data, 'LeetCode')}
      </div>`;
}

async function importFromLeetcode() {
  const request = readLeetcodeImportRequest();
  const result = document.getElementById('leetcode-import-result');

  if (!request.username) {
    showError(result, 'LeetCode 사용자 이름을 먼저 적어 주세요.');
    return;
  }

  setLoading(leetcodeImportButton, true);
  result.innerHTML =
    '<div class="alert"><span class="spinner"></span> 제출 기록을 읽고 있습니다.</div>';

  let data;
  try {
    data = await postJson(
      '/api/import-leetcode',
      request,
      '가져오지 못했습니다.'
    );
  } catch (e) {
    showError(result, e.message);
    return;
  } finally {
    setLoading(leetcodeImportButton, false);
  }
  result.innerHTML = buildLeetcodeImportResultHtml(data);
  loadImportSources();
  loadImportedHistory();
}

leetcodeImportButton.addEventListener('click', importFromLeetcode);
