// 화면에 넣는 HTML 을 안전하게 만든다 — 글자 이스케이프, 외부 HTML 정화, 마크다운 렌더.

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/** 마크다운을 안전한 HTML 로. CDN(marked·DOMPurify)이 막히면 평문으로 폴백한다. */
function renderMarkdown(text) {
  const raw = text || '';
  if (typeof marked === 'undefined' || typeof DOMPurify === 'undefined') {
    return `<pre class="code-block">${escapeHtml(raw)}</pre>`;
  }
  return DOMPurify.sanitize(getMarkdownParser().parse(raw));
}

// GFM 은 `~한 개~` 쌍도 취소선으로 그린다 — AI 답의 범위 표기 `1~2, 3~4` 가 `2, 3` 취소선이 된다.
// 취소선은 `~~두 개~~` 만 인정하고 한 개짜리는 물결표 그대로 그린다. 렌더러가 아니라 토크나이저에서
// 막는다 — 렌더 단계에는 `~…~` 가 이미 한 토큰으로 잘려 와서 그 사이의 인라인 코드·굵게·링크가 깨져 있다.
// GitHub README 는 markdown_escape.py 가 같은 규칙으로 이스케이프한다. marked 는 defer 로 이 파일보다
// 늦게 로드되므로 첫 렌더 때 만든다.
let _markdownParser = null;
function getMarkdownParser() {
  if (!_markdownParser) {
    _markdownParser = new marked.Marked({
      tokenizer: {
        // false → 기본 del 토크나이저(`~~` 취소선), undefined → del 토큰 없이 다음 규칙이 글자로 읽는다.
        del(source) {
          return source.startsWith('~~') ? false : undefined;
        },
      },
    });
  }
  return _markdownParser;
}

/** 외부에서 온 HTML 조각(문제 본문)을 안전한 HTML 로. DOMPurify 가 막히면 평문으로 폴백한다. */
function sanitizeHtml(html) {
  const raw = html || '';
  if (typeof DOMPurify === 'undefined') {
    return `<pre class="code-block">${escapeHtml(raw)}</pre>`;
  }
  return DOMPurify.sanitize(raw);
}
