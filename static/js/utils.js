// 티어 그룹·등급·난이도의 이름과 구간은 서버가 보낸 APP_META(app-meta.js)에서 읽는다.
// 배지 색 클래스는 그룹 key 에 플랫폼 접두어를 붙인 것이다 — 클래스(.tier-*·.cf-*·.lc-*)는 components.css,
// 색 변수(--tier-*·--cf-*·--lc-*)는 tokens.css 에 있어 새 그룹 key 는 두 파일에 다 넣는다.

function tierClass(tier) {
  if (!tier) return '';
  const group = levelGroupOf('boj', tier);
  return group ? `tier-${group.key}` : '';
}

// CF 레이팅 → 등급 색 클래스. 등급 하한보다 낮은 값(레이팅 없음)은 첫 등급이다.
function cfRatingClass(rating) {
  const group =
    levelGroupOf('codeforces', rating) || levelGroupsOf('codeforces')[0];
  return `cf-${group.key}`;
}

// 약칭 배지의 폭 클래스 — 플랫폼마다 하나다(서버 APP_META.badge_sizes, 폭은 tokens.css --w-badge-*).
const getBadgeSizeClass = platform => `badge-${APP_META.badge_sizes[platform]}`;

function tierBadgeHtml(cls, name) {
  return `<span class="tier-badge ${cls}">${name}</span>`;
}

function lcDifficultyClass(tier) {
  const level = levelInfo('leetcode', tier);
  return level ? `lc-${level.group}` : '';
}

// 난이도 선택지 [{value, label}] — 테마·추천 탭의 범위 드롭다운이 쓴다.
function levelItems(platform) {
  return levelsOf(platform).map(level => ({
    value: level.value,
    label: level.label,
  }));
}

// 플랫폼 표 — 라벨·문제 번호 입력 규약·URL·난이도 배지·인앱 뷰어 주소를 한 곳에 둔다.
// 렌더 지점은 `platform === 'codeforces'` 로 갈리지 않고 이 표를 읽는다. 없는 플랫폼은
// throw 한다 — else 로 BOJ 에 떨어지면 새 플랫폼이 boj.kr 링크와 BOJ 티어 배지로 조용히 그려진다.
// 이름·난이도 선택지·기본 범위·등급 구간은 서버 표(APP_META)에서 온다. 여기에는 화면 규약만 둔다.
const platformLabel = id =>
  APP_META.platforms.find(p => p.id === id)?.label || id;

/** 문제 하나의 난이도 그룹 제목. CF 는 레이팅(rating), 나머지는 tier 로 묶는다. */
function levelGroupTitle(platform, value) {
  const group = levelGroupOf(platform, value);
  if (!group) return '';
  return platformSpec(platform).groupTitle(group);
}

/** 카드의 data-tier 이름("Silver IV"·"Gold"·"LeetCode Easy")이 가리키는 난이도 그룹. 대소문자는 가리지 않는다. */
function levelGroupByName(platform, tierName) {
  const name = String(tierName)
    .replace(/^LeetCode\s+/i, '')
    .split(' ')[0]
    .toLowerCase();
  return (
    levelGroupsOf(platform).find(g => g.name.toLowerCase() === name) || null
  );
}

const PLATFORMS = {
  boj: {
    label: platformLabel('boj'),
    refField: 'problem_id',
    placeholder: '예) 1000',
    help: '백준: 숫자만 입력하세요. 예) 1000',
    avgLabel: '평균 레벨',
    avgMono: false,
    // 서버 라벨(TIER_NAMES[int(avg)])과 같은 내림이어야 배지 색과 글자가 맞는다.
    avgTier: avg => Math.floor(avg),
    problemLabel: p => String(p.problem_id ?? p.problem_ref ?? ''),
    problemUrl: p => `https://boj.kr/${p.problem_id ?? p.problem_ref}`,
    difficultyClass: tier => tierClass(tier),
    viewerUrl: ref => `/api/problem/boj/${encodeURIComponent(ref)}`,
    // 카드의 data-tier 는 "Silver IV" 같은 티어 이름이다. 배지 색은 그룹(첫 단어)으로 정해진다.
    viewerBadgeClass: tierName => {
      const group = levelGroupByName('boj', tierName);
      return group ? `tier-${group.key}` : '';
    },
    sqlViewer: false,
    levelValue: p => p.tier,
    groupTitle: group => group.label,
  },
  codeforces: {
    label: platformLabel('codeforces'),
    refField: 'problem_ref',
    placeholder: '예) 4A 또는 4/A',
    help: 'Codeforces: contestId + index 형식. 예) 4A, 4/A',
    avgLabel: '평균 레이팅',
    avgMono: true,
    avgTier: avg => Math.floor(avg),
    problemLabel: p => p.problem_ref,
    // 파싱 실패 시에도 BOJ 로 흘려보내지 않는다.
    problemUrl: p =>
      cfRefToUrl(p.problem_ref) || 'https://codeforces.com/problemset',
    // 서버가 CF 리뷰의 tier 를 항상 0 으로 준다 — 배지에 색이 없다.
    difficultyClass: () => '',
    viewerUrl: ref => `/api/problem/cf/${ref}`,
    viewerBadgeClass: tierName =>
      cfRatingClass(Number(String(tierName).replace(/[^0-9]/g, ''))),
    sqlViewer: false,
    levelValue: p => p.rating,
    // 등급 이름만으로는 구간이 안 보여 범위를 붙인다.
    groupTitle: group =>
      `${group.label} · ${group.lo}${group.hi === null ? '+' : `–${group.hi}`}`,
  },
  leetcode: {
    label: platformLabel('leetcode'),
    refField: 'problem_ref',
    placeholder: '예) 175, two-sum 또는 문제 URL',
    help: 'LeetCode: 번호, slug, 문제 URL 중 하나. 예) 175, two-sum',
    avgLabel: '평균 난이도',
    avgMono: false,
    // 서버 라벨(lc_difficulty_label(int(avg + 0.5)))과 같은 half-up 반올림 — 2.5 는 양쪽 다 Hard 다.
    avgTier: avg => Math.round(avg),
    // problem_ref 는 slug 라 화면에는 번호를 쓴다. 번호가 없는 행(뷰어에서 넘어온 폼)은 slug 다.
    problemLabel: p => String(p.problem_id || p.problem_ref || ''),
    problemUrl: p =>
      `https://leetcode.com/problems/${encodeURIComponent(p.problem_ref)}/`,
    difficultyClass: tier => lcDifficultyClass(tier),
    viewerUrl: slug => `/api/problem/lc/${encodeURIComponent(slug)}`,
    // 카드의 data-tier 는 "Easy" 또는 "LeetCode Easy" 다.
    viewerBadgeClass: tierName => {
      const group = levelGroupByName('leetcode', tierName);
      return group ? `lc-${group.key}` : '';
    },
    sqlViewer: true,
    levelValue: p => p.tier,
    groupTitle: group => group.label,
  },
};

function platformSpec(platform) {
  const spec = PLATFORMS[platform || 'boj'];
  if (!spec) throw new Error(`지원하지 않는 플랫폼: ${platform}`);
  return spec;
}

function difficultyClass(platform, tier) {
  return platformSpec(platform).difficultyClass(tier);
}

// 효율 판정 키·이름은 서버 표(APP_META.efficiencies)에서 온다. EFF_PENDING 은 리뷰 없이 등록한 행의 마커다.
const EFF_PENDING = APP_META.pending_efficiency;
const _effInfo = e => APP_META.efficiencies.find(info => info.key === e);

function effClass(e) {
  return _effInfo(e) ? `eff-${e}` : '';
}

function effLabel(e) {
  const info = _effInfo(e);
  return info ? `${info.mark} ${info.label}` : e;
}

function problemLabel(problem) {
  return platformSpec(problem.platform).problemLabel(problem);
}

/** 추천·테마 문제 목록의 행 하나 — 약칭 배지 · 제목 · #번호 · (extra) 테마 라벨. 누르면 인앱 뷰어로 연다.
 *  problem 은 서버 문제 dict 다. id 는 플랫폼 식별자(BOJ 번호·CF ref·LC slug)이고, CF 문제는 rating 을 갖는다. */
function problemRowHtml(platform, problem, extra = '') {
  const level = levelInfo(platform, platformSpec(platform).levelValue(problem));
  // CF 는 레이팅으로 색이 갈린다 — 표의 difficultyClass 는 리뷰(tier 0)용이라 색이 없다.
  const badgeClass =
    problem.rating != null
      ? cfRatingClass(problem.rating)
      : difficultyClass(platform, problem.tier);
  const tierName = problem.tier_name || `*${problem.rating}`;
  const label = problemLabel({
    platform,
    problem_id: problem.problem_id,
    problem_ref: String(problem.id),
  });
  const badgeTitle = escapeHtml(level?.label ?? tierName);
  return `
    <div class="problem-row is-clickable"
         data-platform="${escapeHtml(platform)}"
         data-ref="${escapeHtml(String(problem.id))}"
         data-title="${escapeHtml(problem.title)}"
         data-tier="${escapeHtml(tierName)}">
      <span class="tier-badge ${badgeClass} ${level ? getBadgeSizeClass(platform) : ''}"
            title="${badgeTitle}">${escapeHtml(level?.short ?? tierName)}</span>
      <span class="problem-row-title">${escapeHtml(problem.title)}
        <span class="problem-row-id">#${escapeHtml(label)}</span></span>
      ${extra ? `<span class="problem-row-tags">${extra}</span>` : ''}
    </div>`;
}

/** 페이지 버튼 목록을 그린다. 리뷰 기록 탭과 가져온 기록 탭이 함께 쓴다.
 *  @param {HTMLElement} pager  버튼을 담을 컨테이너
 *  @param {number} page        현재 페이지(1부터)
 *  @param {number} totalPages  전체 페이지 수
 *  @param {function(number)} onGo  페이지 번호를 받는 이동 콜백 */
function renderPager(pager, page, totalPages, onGo) {
  if (!pager) return;
  // innerHTML 교체는 포커스를 <body> 로 떨어뜨린다 — 키보드로 페이지를 넘기던 사용자가
  // 매번 다시 Tab 을 눌러야 한다. 교체 전 포커스가 페이저 안에 있었는지 기록해 둔다.
  const hadFocus = pager.contains(document.activeElement);
  if (totalPages <= 1) {
    pager.innerHTML = '';
    return;
  }

  let html = `<button class="page-btn" ${page === 1 ? 'disabled' : ''} data-page="${page - 1}">‹</button>`;
  let start = Math.max(1, page - 3);
  const end = Math.min(totalPages, start + 6);
  if (end - start < 6) start = Math.max(1, end - 6);

  if (start > 1)
    html += `<button class="page-btn" data-page="1">1</button>${start > 2 ? '<span class="page-ellipsis">…</span>' : ''}`;
  for (let i = start; i <= end; i++) {
    html += `<button class="page-btn ${i === page ? 'active' : ''}" data-page="${i}">${i}</button>`;
  }
  if (end < totalPages)
    html += `${end < totalPages - 1 ? '<span class="page-ellipsis">…</span>' : ''}<button class="page-btn" data-page="${totalPages}">${totalPages}</button>`;
  html += `<button class="page-btn" ${page === totalPages ? 'disabled' : ''} data-page="${page + 1}">›</button>`;
  pager.innerHTML = html;
  if (hadFocus) pager.querySelector('.page-btn.active')?.focus();

  pager.querySelectorAll('.page-btn:not([disabled])').forEach(btn => {
    btn.addEventListener('click', () => onGo(Number(btn.dataset.page)));
  });
}

/** 요소에서 본 CSS 길이 토큰(px)을 숫자로. 토큰은 tokens.css 에 px 로 정의돼 있어야 한다. */
function cssPx(el, name) {
  return parseFloat(getComputedStyle(el).getPropertyValue(name)) || 0;
}

/** 입력이 멈춘 뒤 한 번만 실행한다. */
function debounce(fn, ms = 250) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/** 난이도 그룹 키를 tier 범위로 푼다. 경계는 서버 표(APP_META)의 백준 그룹이다.
 *  그룹은 solved.ac 티어 1~30 체계라 platform 을 boj 로 함께 고정한다. */
function tierGroupParams(key) {
  const group = tierFilterGroups().find(g => g.key === key);
  if (!group) return {};
  return {tier_min: group.lo, tier_max: group.hi, platform: 'boj'};
}

/** 저장된 시각 문자열을 Date 로. 오프셋이 없으면 UTC 로 본다
 *  (서버 `timestamps.parse_stored` 와 같은 규칙). JS 는 오프셋 없는 ISO 를 로컬 시각으로 읽는다. */
function parseStoredTime(value) {
  const s = String(value || '').trim();
  if (!s) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(s);
  const d = new Date(hasZone ? s : `${s}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** 보는 사람의 시간대 기준 `YYYY-MM-DD`. 저장값은 UTC 라 문자열을 자르면 안 된다. */
function localDate(value) {
  const d = parseStoredTime(value);
  if (!d) return '';
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** 객체를 쿼리스트링으로. 빈 값은 뺀다(서버 기본값 사용). */
function listQuery(params) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== '' && v !== null && v !== undefined) sp.set(k, String(v));
  });
  return sp.toString();
}

function cfRefToUrl(ref) {
  const m = String(ref || '')
    .replace(/[^0-9A-Za-z]/g, '')
    .match(/^(\d+)([A-Za-z][A-Za-z0-9]*)$/);
  return m
    ? `https://codeforces.com/problemset/problem/${m[1]}/${m[2].toUpperCase()}`
    : '';
}

function problemUrl(problem) {
  // href 에 들어가므로 http(s) 만 통과시킨다 — escapeHtml 은 `javascript:` 를 막지 못한다.
  if (/^https?:\/\//i.test(problem.problem_url || ''))
    return problem.problem_url;
  return platformSpec(problem.platform).problemUrl(problem);
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function setLoading(btn, loading) {
  btn.disabled = loading;
  if (loading) {
    btn.innerHTML = `<span class="spinner spinner-sm"></span> ${escapeHtml(btn.dataset.loadingLabel || '처리 중...')}`;
  } else {
    // dataset.label 은 평문이라 textContent 로 되돌린다.
    btn.textContent = btn.dataset.label;
  }
}

function showError(container, msg) {
  // 먼저 보이게 한 뒤 내용을 넣는다 — display:none 중의 변경은 aria-live 가 읽지 않는다.
  container.classList.remove('hidden');
  container.innerHTML = `<div class="alert alert-error">${escapeHtml(msg)}</div>`;
}

async function fetchJsonOk(url, options, fallbackMsg) {
  const res = await fetch(url, options);
  const text = await res.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch (e) {
    // JSON 이 아닌 응답(프록시 오류 페이지 등) — 본문 앞머리를 함께 보여준다.
    throw new Error(`응답 형식 오류(${res.status}): ${text.slice(0, 100)}`);
  }
  // 422 의 detail 은 객체 배열이라 errorDetail 로 편다.
  if (!res.ok) throw new Error(errorDetail(data) || fallbackMsg);
  return data;
}

function errorDetail(data) {
  const d = data && data.detail;
  if (Array.isArray(d))
    return d
      .map(e => (e && e.msg) || '')
      .filter(Boolean)
      .join(' / ');
  return typeof d === 'string' ? d : '';
}

/** 마크다운을 안전한 HTML 로. CDN(marked·DOMPurify)이 막히면 평문으로 폴백한다. */
function renderMarkdown(text) {
  const raw = text || '';
  if (typeof marked === 'undefined' || typeof DOMPurify === 'undefined') {
    return `<pre class="code-block">${escapeHtml(raw)}</pre>`;
  }
  return DOMPurify.sanitize(markdownParser().parse(raw));
}

// GFM 은 `~한 개~` 쌍도 취소선으로 그린다 — AI 답의 범위 표기 `1~2, 3~4` 가 `2, 3` 취소선이 된다.
// 취소선은 `~~두 개~~` 만 인정하고 한 개짜리는 물결표 그대로 그린다. 렌더러가 아니라 토크나이저에서
// 막는다 — 렌더 단계에는 `~…~` 가 이미 한 토큰으로 잘려 와서 그 사이의 인라인 코드·굵게·링크가 깨져 있다.
// GitHub README 는 markdown_escape.py 가 같은 규칙으로 이스케이프한다. marked 는 defer 로 이 파일보다
// 늦게 로드되므로 첫 렌더 때 만든다.
let _markdownParser = null;
function markdownParser() {
  if (!_markdownParser) {
    _markdownParser = new marked.Marked({
      tokenizer: {
        // false → 기본 del 토크나이저(`~~` 취소선), undefined → del 토큰 없이 다음 규칙이 글자로 읽는다.
        del(src) {
          return src.startsWith('~~') ? false : undefined;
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

/** div 를 버튼처럼 쓰는 곳에 role·tabindex·키보드 핸들러를 함께 건다. */
function makeRowActivatable(el, onActivate) {
  el.setAttribute('role', 'button');
  el.setAttribute('tabindex', '0');

  // 행 안의 링크·버튼은 자기 동작을 한다.
  const fromChildControl = e =>
    e.target !== el && e.target.closest('a, button');

  el.addEventListener('click', e => {
    if (fromChildControl(e)) return;
    onActivate(e);
  });
  el.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    if (fromChildControl(e)) return;
    e.preventDefault();
    onActivate(e);
  });
}

// 코드 본문에서 제출 언어를 추론한다. 반환값 도메인은 #code-language 의 option value 와
// 같고, 맞는 것이 없으면 '' 다. 순서가 규칙이다 — 좁은 마커가 먼저, 공유 마커가 나중.
const _LANG_PATTERNS = [
  // 1) 한 언어에만 나타나는 선언·호출 형태
  ['Kotlin', /\bfun\s+\w+\s*\(|\breadLine\(\)!!|\bval\s+\w+\s*=/],
  ['Rust', /\bfn\s+main\s*\(|\blet\s+mut\b|\buse\s+std::/],
  ['Go', /\bpackage\s+main\b|\bfmt\.(?:Print|Scan|Sprint|Fprint)/],
  ['C#', /\busing\s+System\b|\bConsole\s*\.\s*(?:Write|Read)/],
  [
    'Java',
    /\bpublic\s+class\b|\bSystem\s*\.\s*out\b|\bBufferedReader\b|\bScanner\b|\bimport\s+java\./,
  ],
  [
    'Swift',
    /\bimport\s+Foundation\b|\breadLine\(\)!(?!!)|\bfunc\s+\w+\s*\([^)]*\)\s*(?:->|\{)/,
  ],
  // 2) C 계열 — C++ 고유 마커가 있으면 C++, 없으면 C
  [
    'GNU C++17',
    /\bstd::|\bcout\b|\bcin\b|\busing\s+namespace\s+std\b|\bvector\s*<|\bendl\b/,
  ],
  ['C', /#include\b|\bprintf\s*\(|\bscanf\s*\(/],
  // 3) Ruby 는 C 뒤. `puts(…)`·`gets(…)` 는 C 표준 함수이기도 해 괄호 없는 관용형만 본다.
  [
    'Ruby',
    /\bputs\s+[^(\s]|\bgets\s*\.|\.to_i\b|\.to_s\b|^\s*(?:def|class|module)\s+\w[\s\S]*?^\s*end\s*$/m,
  ],
  // 4) TypeScript 는 JavaScript 의 상위집합이라 타입 표기로만 구분된다
  [
    'TypeScript',
    /\binterface\s+\w+\s*\{|:\s*(?:string|number|boolean|void|any)\b|\bas\s+(?:string|number)\b/,
  ],
  // 5) 여러 언어가 공유하는 마커
  ['JavaScript', /\bconsole\s*\.\s*log\b|\brequire\s*\(|\bdocument\s*\./],
  [
    'Python 3',
    /\bdef\s+\w+\s*\(|\bprint\s*\(|\binput\s*\(|\brange\s*\(|\bimport\s+\w/,
  ],
  // 6) SQL 은 마지막 — 다른 언어의 문자열 안에 든 SELECT 가 먼저 잡히지 않게. 대소문자를 패턴에
  //    적는다(테스트 파서가 플래그를 옮기지 않는다).
  ['MySQL', /\b(?:SELECT|select)\b[\s\S]*?\b(?:FROM|from)\b/],
];

function detectLanguage(code) {
  const src = code || '';
  for (const [language, pattern] of _LANG_PATTERNS) {
    if (pattern.test(src)) return language;
  }
  return '';
}
