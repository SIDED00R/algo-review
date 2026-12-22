// 리뷰 한 회차의 내용 — 판정과 복잡도, 더 나은 방법, 고칠 점과 잘한 점, 설명. 코드 리뷰 화면과 기록 창이 함께 쓴다.
// review 는 `/api/review` 응답이거나 `/api/reviews/problem/{platform}/{ref}` 의 한 회차다.

function buildSummaryItemHtml(label, value, valueClass = '') {
  return `
    <div class="summary-item">
      <div class="summary-label">${escapeHtml(label)}</div>
      <div class="summary-value ${valueClass}">${escapeHtml(value)}</div>
    </div>`;
}

/** 판정과 복잡도. 값이 없는 칸은 만들지 않는다. */
function buildReviewSummaryHtml(review) {
  const items = [
    buildSummaryItemHtml(
      '판정',
      getEfficiencyLabel(review.efficiency),
      getEfficiencyClass(review.efficiency)
    ),
  ];
  if (review.complexity)
    items.push(buildSummaryItemHtml('시간복잡도', review.complexity));
  if (review.space_complexity)
    items.push(buildSummaryItemHtml('공간복잡도', review.space_complexity));
  if (review.solve_seconds)
    items.push(
      buildSummaryItemHtml('풀이 시간', formatDuration(review.solve_seconds))
    );
  return `<div class="summary-grid">${items.join('')}</div>`;
}

function buildPointsHtml(heading, points) {
  if (!points?.length) return '';
  const itemsHtml = points.map(point => `<li>${escapeHtml(point)}</li>`);
  return `<div class="points"><h3>${heading}</h3><ul>${itemsHtml.join('')}</ul></div>`;
}

function buildReviewFeedbackHtml(review) {
  const betterHtml = review.better_algorithm
    ? `<div class="points"><h3>더 나은 방법</h3><p>${escapeHtml(review.better_algorithm)}</p></div>`
    : '';
  const feedbackHtml = review.feedback
    ? `<div class="points"><h3>설명</h3><div class="markdown-body">${renderMarkdown(review.feedback)}</div></div>`
    : '';
  return `${betterHtml}${buildPointsHtml('고칠 점', review.weaknesses)}${buildPointsHtml('잘한 점', review.strengths)}${feedbackHtml}`;
}

/** 어느 문제의 리뷰인지 — 원래 사이트로 가는 제목과 태그. */
function buildReviewProblemHtml(review) {
  const tagsHtml = (review.tags || [])
    .map(tag => `<span class="tag">${escapeHtml(tag)}</span>`)
    .join('');
  return `
    <div class="review-problem">
      <a href="${escapeHtml(getProblemUrl(review))}" target="_blank" rel="noopener noreferrer">${escapeHtml(review.title)}</a>
      <span class="cell-muted">${escapeHtml(getProblemName(review))}</span>
      <span class="tag-list">${tagsHtml}</span>
    </div>`;
}
