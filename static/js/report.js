const reportButton = document.getElementById('report-btn');
reportButton.dataset.label = '리포트 생성';
reportButton.dataset.loadingLabel = '리포트 생성 중...';

// 요청 세대 토큰 — 플랫폼을 바꿔 연속 생성하면 늦게 온 이전 플랫폼 응답이 새 결과를 덮는다.
let _reportToken = 0;

let selectedReportPlatform = APPLICATION_METADATA.default_statistics_platform;
document.querySelectorAll('[data-report-platform]').forEach(button => {
  button.addEventListener('click', () => {
    if (button.dataset.reportPlatform === selectedReportPlatform) return;
    selectedReportPlatform = button.dataset.reportPlatform;
    document
      .querySelectorAll('[data-report-platform]')
      .forEach(toggleButton => {
        const isActive = toggleButton === button;
        toggleButton.classList.toggle('active', isActive);
        toggleButton.setAttribute('aria-pressed', String(isActive));
      });
    // 이전 플랫폼 리포트를 지운다 — stats 처럼 자동 재요청하지는 않는다(LLM 10~20초).
    // 남겨 두면 "토글=CF, 화면=BOJ 리포트" 라는 조용한 불일치가 된다.
    const result = document.getElementById('report-result');
    if (result.innerHTML.trim()) {
      // 진행 중인 이전 플랫폼 요청을 무효화한다. 그 요청의 finally 는 토큰이 갈려
      // 버튼을 되돌리지 않으므로, 무효화한 쪽에서 버튼 상태도 함께 되돌린다.
      _reportToken++;
      setLoading(reportButton, false);
      result.innerHTML =
        '<div class="alert alert-info">플랫폼을 바꿨습니다. \'리포트 생성\'을 눌러주세요.</div>';
    }
  });
});

reportButton.addEventListener('click', async () => {
  const result = document.getElementById('report-result');
  const token = ++_reportToken;
  setLoading(reportButton, true);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 종합 분석 중입니다... (10~20초 소요)</div>';

  try {
    const data = await fetchJsonOk(
      `/api/report?platform=${selectedReportPlatform}`,
      undefined,
      '실패'
    );
    if (token !== _reportToken) return;
    result.innerHTML = `
      <div class="result-card">
        <div class="feedback-box">
          <h4>📊 종합 분석 리포트</h4>
          <div class="markdown-body">${renderMarkdown(data.report)}</div>
        </div>
      </div>`;
  } catch (e) {
    if (token !== _reportToken) return;
    showError(result, e.message);
  } finally {
    if (token === _reportToken) setLoading(reportButton, false);
  }
});
