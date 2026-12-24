// 리뷰 한 회차의 내용 — 판정과 복잡도, 더 나은 방법, 고칠 점과 잘한 점, 설명. 코드 리뷰 화면과 기록 창이 함께 쓴다.
// review 는 `/api/review` 응답이거나 `/api/reviews/problem/{platform}/{problem_reference}` 의 한 회차다.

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
  if (review.complexity) {
    items.push(buildSummaryItemHtml('시간복잡도', review.complexity));
  }
  if (review.space_complexity) {
    items.push(buildSummaryItemHtml('공간복잡도', review.space_complexity));
  }
  if (review.solve_seconds) {
    items.push(
      buildSummaryItemHtml('풀이 시간', formatDuration(review.solve_seconds))
    );
  }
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
  // 비슷한 지난 지적은 showSimilarWeaknesses 가 나중에 채운다.
  return `${betterHtml}${buildPointsHtml('고칠 점', review.weaknesses)}<div class="points hidden" data-similar-weaknesses></div>${buildPointsHtml('잘한 점', review.strengths)}${feedbackHtml}`;
}

function buildSimilarWeaknessHtml(group) {
  const itemsHtml = group.items.map(
    item => `
      <li>${escapeHtml(item.text)}
        <button type="button" class="btn-ghost" data-similar-platform="${escapeHtml(item.platform)}"
          data-similar-reference="${escapeHtml(item.problem_reference)}"
          data-similar-review-id="${item.review_id}">${escapeHtml(item.title)}</button>
        <span class="hint">${escapeHtml(formatLocalDate(item.created_at))}</span>
      </li>`
  );
  return `
    <p>${escapeHtml(group.weakness)} <span class="hint">지난 ${group.problem_count}문제</span></p>
    <ul>${itemsHtml.join('')}</ul>`;
}

/** 다른 문제에서 받은 비슷한 지적을 고칠 점 아래에 채운다. 없거나 불러오지 못하면 자리를 숨겨 둔다. */
async function showSimilarWeaknesses(container, review) {
  if (!review.weaknesses?.length) return;
  const box = container.querySelector('[data-similar-weaknesses]');
  let data;
  try {
    data = await fetchJsonOk(`/api/reviews/${review.id}/similar-weaknesses`);
  } catch {
    // 곁들이는 정보라 없어도 리뷰는 그대로 읽을 수 있다.
    return;
  }
  const groups = data.weaknesses;
  if (!groups.length) return;
  box.innerHTML = `<h3>전에도 받은 지적</h3>${groups.map(buildSimilarWeaknessHtml).join('')}`;
  box.classList.remove('hidden');
  box.querySelectorAll('[data-similar-reference]').forEach(button => {
    const {similarPlatform, similarReference, similarReviewId} = button.dataset;
    button.addEventListener('click', () =>
      openReviewModal(
        similarPlatform,
        similarReference,
        0,
        Number(similarReviewId)
      )
    );
  });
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
