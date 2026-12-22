// 두 코드의 줄 단위 차이 — 리뷰 기록 창에서 이전 회차와 비교할 때 쓴다.

// 비교표 칸 수 상한. 넘으면 브라우저가 멈출 만큼 느려져 비교하지 않는다.
const MAX_DIFF_CELLS = 4_000_000;

/** 두 줄 목록의 최장 공통 부분 수열 길이 표. lengths[i][j] 는 before[i:] 와 after[j:] 의 길이다. */
function buildCommonLengths(before, after) {
  const lengths = Array.from(
    {length: before.length + 1},
    () => new Uint32Array(after.length + 1)
  );
  for (let i = before.length - 1; i >= 0; i--) {
    for (let j = after.length - 1; j >= 0; j--) {
      lengths[i][j] =
        before[i] === after[j]
          ? lengths[i + 1][j + 1] + 1
          : Math.max(lengths[i + 1][j], lengths[i][j + 1]);
    }
  }
  return lengths;
}

/** [{kind: 'same'|'removed'|'added', text}] 를 위에서부터 준다. 너무 길어 비교할 수 없으면 null. */
function compareCodeLines(beforeCode, afterCode) {
  const before = splitCodeLines(beforeCode);
  const after = splitCodeLines(afterCode);
  if (before.length * after.length > MAX_DIFF_CELLS) return null;
  const lengths = buildCommonLengths(before, after);
  const lines = [];
  let i = 0;
  let j = 0;
  while (i < before.length || j < after.length) {
    if (i < before.length && j < after.length && before[i] === after[j]) {
      lines.push({kind: 'same', text: before[i]});
      i++;
      j++;
    } else if (
      j === after.length ||
      (i < before.length && lengths[i + 1][j] >= lengths[i][j + 1])
    ) {
      lines.push({kind: 'removed', text: before[i++]});
    } else {
      lines.push({kind: 'added', text: after[j++]});
    }
  }
  return lines;
}

/** 줄 끝 공백과 줄바꿈 방식(\r\n)의 차이는 바뀐 것으로 보지 않는다. */
function splitCodeLines(code) {
  return String(code || '')
    .trimEnd()
    .split('\n')
    .map(line => line.trimEnd());
}

const DIFF_MARKS = {same: ' ', removed: '-', added: '+'};

/** 이전 코드에서 지금 코드로 바뀐 줄을 표시한 HTML. */
function buildCodeDiffHtml(beforeCode, afterCode) {
  const lines = compareCodeLines(beforeCode, afterCode);
  if (!lines)
    return '<div class="alert alert-info">코드가 길어 비교할 수 없습니다.</div>';
  if (lines.every(line => line.kind === 'same'))
    return '<div class="alert alert-info">이전 회차와 코드가 같습니다.</div>';
  const linesHtml = lines
    .map(
      line =>
        `<span class="diff-line diff-${line.kind}">${DIFF_MARKS[line.kind]} ${escapeHtml(line.text)}</span>`
    )
    .join('');
  return `<pre class="code-block code-diff">${linesHtml}</pre>`;
}
