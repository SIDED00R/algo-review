// 화면에 넣는 HTML 을 안전하게 만든다 — 글자 이스케이프, 외부 HTML 정화, 마크다운 렌더. 글 속의 수식도 그린다.

// marked 는 defer 라 이 파일보다 늦게 로드된다. 첫 렌더 때 만든다.
let markdownParser = null;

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

// 취소선은 `~~두 개~~` 만 인정한다. GFM 은 `~한 개~` 도 취소선이라 범위 표기 `1~2, 3~4` 의 `2, 3` 에 줄이 그어진다.
// 렌더 단계에는 `~…~` 가 이미 한 토큰으로 잘려 그 안의 인라인 코드·굵게·링크가 깨져 있어 토크나이저에서 막는다.
// GitHub README 의 물결표는 services/markdown_escape.py 가 이스케이프한다.
function getMarkdownParser() {
  if (!markdownParser) {
    markdownParser = new marked.Marked({
      tokenizer: {
        // false → 기본 del 토크나이저(`~~` 취소선), undefined → del 토큰 없이 다음 규칙이 글자로 읽는다.
        del(source) {
          return source.startsWith('~~') ? false : undefined;
        },
      },
    });
  }
  return markdownParser;
}

/** AI 가 쓴 글의 $…$ 수식을 그린다. KaTeX 가 막히면 글자 그대로 둔다. */
function renderTextMath(element) {
  if (typeof renderMathInElement === 'undefined') return;
  renderMathInElement(element, {
    delimiters: [
      {left: '$$', right: '$$', display: true},
      {left: '$', right: '$', display: false},
    ],
    throwOnError: false,
  });
}

/** 외부에서 온 HTML 조각(문제 본문)을 안전한 HTML 로. DOMPurify 가 막히면 평문으로 폴백한다. */
function sanitizeHtml(html) {
  const raw = html || '';
  if (typeof DOMPurify === 'undefined') {
    return `<pre class="code-block">${escapeHtml(raw)}</pre>`;
  }
  return DOMPurify.sanitize(raw);
}
