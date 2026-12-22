const leetcodeImportButton = document.getElementById('lc-import-btn');
leetcodeImportButton.dataset.label = 'LeetCode에서 가져오기';
leetcodeImportButton.dataset.loadingLabel = '가져오는 중...';

// 입력 칸을 요청 본문으로 읽는다. 빈 칸은 null 로 보낸다.
function readLeetcodeImportRequest() {
  const githubRepository = (
    document.getElementById('lc-gh-repo')?.value || ''
  ).trim();
  const githubToken = (
    document.getElementById('lc-gh-token')?.value || ''
  ).trim();
  return {
    username: document.getElementById('lc-username').value.trim(),
    count: Number(document.getElementById('lc-count').value),
    session: document.getElementById('lc-session').value.trim() || null,
    github_repository: githubRepository || null,
    github_token: githubToken || null,
    is_automatic: document.getElementById('lc-automatic').checked,
  };
}

function buildLeetcodeImportResultHtml(data) {
  const sourceNoticeHtml = data.has_source
    ? '<br><span class="hint">소스 코드 포함 항목이 있어 AI 리뷰까지 바로 이어갈 수 있습니다.</span>'
    : '<br><span class="hint">현재는 코드 없이 최근 AC 목록만 가져왔습니다. ' +
      'LEETCODE_SESSION 쿠키를 넣으면 본인 AC 코드까지 가져옵니다.</span>';

  const githubNoticeHtml =
    data.github_pushed > 0
      ? `<br><span class="hint-ok">GitHub <b>${escapeHtml(data.github_repository)}</b>에 ` +
        `<b>${data.github_pushed}</b>개 push 완료 (LeetCode/ 폴더)</span>`
      : '';

  return `
      <div class="alert alert-ok">
        완료! <b>${escapeHtml(data.username)}</b>의 LeetCode 기록 <b>${data.total_found}</b>개 확인 →
        <b>${data.imported}</b>개 새로 저장, <b>${data.skipped}</b>개 이미 있음
        ${sourceNoticeHtml}${githubNoticeHtml}
      </div>`;
}

async function importFromLeetcode() {
  const request = readLeetcodeImportRequest();
  const result = document.getElementById('lc-import-result');

  if (!request.username) {
    showError(result, 'LeetCode 사용자 이름을 입력하세요.');
    return;
  }

  setLoading(leetcodeImportButton, true);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> LeetCode 제출 기록을 가져오는 중입니다...</div>';

  try {
    const data = await fetchJsonOk(
      '/api/import-leetcode',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(request),
      },
      '가져오기 실패'
    );
    result.innerHTML = buildLeetcodeImportResultHtml(data);
    loadImportSources();
    loadImportedHistory();
  } catch (e) {
    showError(result, e.message);
  } finally {
    setLoading(leetcodeImportButton, false);
  }
}

leetcodeImportButton.addEventListener('click', importFromLeetcode);
