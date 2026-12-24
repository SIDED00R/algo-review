// 문제·리뷰를 화면에 그리는 규칙 — 플랫폼 표, 난이도 육각형과 칸, 문제 이름·URL, 효율 판정 이름.
// 난이도 색 클래스는 플랫폼 접두어(levelClassPrefix)에 서버가 준 그룹 key 를 붙인 것이다. 클래스(.tier-* 등)는
// components.css, 색 변수(--tier-* 등)는 tokens.css 에 있어 새 그룹 key 는 두 파일에 다 넣는다.

const LONG_LEVEL_CHARACTERS = 4;
const UNKNOWN_LEVEL_TEXT = '–';

// clients/codeforces.py 의 _FIRST_GYM_CONTEST_ID 와 함께 바꾼다.
const FIRST_GYM_CONTEST_ID = 100_001;

// 리뷰 없이 등록한 행의 마커. 효율 판정 키와 이름은 서버 표(APPLICATION_METADATA.efficiencies)에서 온다.
const PENDING_EFFICIENCY = APPLICATION_METADATA.pending_efficiency;

// 플랫폼마다 다른 화면 규약 — 약칭, 문제 번호 입력, URL, 난이도 해석, 인앱 뷰어 주소.
// 이름·난이도 선택지·등급 구간은 서버 표(APPLICATION_METADATA)에서 온다.
// referencePattern 은 찾기 창에 친 글자가 그 플랫폼의 문제 번호인지 고르는 데 쓴다. 맞는 번호인지는 서버가 판정한다.
const PLATFORMS = {
  boj: {
    label: getPlatformLabel('boj'),
    shortLabel: '백',
    levelClassPrefix: 'tier-',
    referenceField: 'problem_id',
    placeholder: '예) 1000',
    help: '백준: 숫자만 입력하세요. 예) 1000',
    referencePattern: /^\d+$/,
    averageLabel: '평균 레벨',
    getProblemLabel: problem =>
      String(problem.problem_id ?? problem.problem_reference ?? ''),
    getProblemUrl: problem =>
      `https://www.acmicpc.net/problem/${problem.problem_id ?? problem.problem_reference}`,
    findLevel: problem =>
      findLevel('boj', problem.tier) ||
      findLevelByName('boj', problem.tier_name),
    getViewerUrl: reference =>
      `/api/problem/boj/${encodeURIComponent(reference)}`,
    supportsSql: false,
  },
  codeforces: {
    label: getPlatformLabel('codeforces'),
    shortLabel: 'CF',
    levelClassPrefix: 'codeforces-',
    referenceField: 'problem_reference',
    placeholder: '예) 4A 또는 4/A',
    help: 'Codeforces: contestId + index 형식. 예) 4A, 4/A',
    referencePattern: /^\d+\s*[-/_ ]?\s*[a-z][a-z0-9]*$/i,
    averageLabel: '평균 레이팅',
    getProblemLabel: problem => problem.problem_reference,
    // 파싱 실패 시에도 BOJ 로 흘려보내지 않는다.
    getProblemUrl: problem =>
      getCodeforcesProblemUrl(problem.problem_reference) ||
      'https://codeforces.com/problemset',
    // 리뷰의 tier 는 항상 0 이고 레이팅은 이름("Codeforces 1400")에 있다.
    findLevel: problem => {
      const rating = Number(problem.rating) || readDigits(problem.tier_name);
      if (!rating) return null;
      const group = findLevelGroup('codeforces', rating);
      return {
        value: rating,
        short: String(rating),
        label: `Codeforces ${rating}`,
        group: (group || getLevelGroups('codeforces')[0]).key,
      };
    },
    getViewerUrl: reference => `/api/problem/codeforces/${reference}`,
    supportsSql: false,
  },
  leetcode: {
    label: getPlatformLabel('leetcode'),
    shortLabel: 'LC',
    levelClassPrefix: 'leetcode-',
    referenceField: 'problem_reference',
    placeholder: '예) 175, two-sum 또는 문제 URL',
    help: 'LeetCode: 번호, slug, 문제 URL 중 하나. 예) 175, two-sum',
    // 하이픈 없는 slug(triangle)는 제목 검색과 구분되지 않아 뺀다.
    referencePattern:
      /^(?:\d+|[a-z0-9]+(?:-[a-z0-9]+)+|https?:\/\/(?:www\.)?leetcode\.(?:com|cn)\/problems\/\S+)$/i,
    averageLabel: '평균 난이도',
    // problem_reference 는 slug 라 화면에는 번호를 쓴다. 번호가 없는 행(뷰어에서 넘어온 폼)은 slug 다.
    getProblemLabel: problem =>
      String(problem.problem_id || problem.problem_reference || ''),
    getProblemUrl: problem =>
      `https://leetcode.com/problems/${encodeURIComponent(problem.problem_reference)}/`,
    findLevel: problem =>
      findLevel('leetcode', problem.tier) ||
      findLevelByName('leetcode', problem.tier_name),
    getViewerUrl: slug => `/api/problem/leetcode/${encodeURIComponent(slug)}`,
    supportsSql: true,
  },
};

function getPlatformLabel(id) {
  return (
    APPLICATION_METADATA.platforms.find(platform => platform.id === id)
      ?.label || id
  );
}

const readDigits = text => Number(String(text || '').replace(/[^0-9]/g, ''));

/** 난이도 이름("Silver IV"·"Easy"·"LeetCode Easy")이 가리키는 난이도. 대소문자는 가리지 않는다. */
function findLevelByName(platform, tierName) {
  const name = String(tierName || '')
    .replace(/^LeetCode\s+/i, '')
    .toLowerCase();
  return (
    getLevels(platform).find(level => level.name.toLowerCase() === name) || null
  );
}

/** 플랫폼의 화면 규약. 빈 값은 백준으로 보고, 모르는 플랫폼이면 던진다. */
function getPlatformSpecification(platform) {
  const specification = PLATFORMS[platform || 'boj'];
  if (!specification) throw new Error(`지원하지 않는 플랫폼: ${platform}`);
  return specification;
}

/** 문제의 난이도 {value, short, label, group}. 난이도를 모르면 null.
 *  problem 은 서버가 준 문제나 리뷰다 — tier·tier_name·rating 중 있는 것으로 정한다. */
function findProblemLevel(platform, problem) {
  return getPlatformSpecification(platform).findLevel(problem);
}

const getLevelClass = (platform, level) =>
  level
    ? `${getPlatformSpecification(platform).levelClassPrefix}${level.group}`
    : '';

/** 난이도 육각형. sizeClass 는 hexagon-sm·hexagon-lg·hexagon-xl 중 하나이고 비우면 기본 크기다. */
function buildHexagonHtml(platform, problem, sizeClass = '') {
  const level = findProblemLevel(platform, problem);
  const text = level?.short ?? UNKNOWN_LEVEL_TEXT;
  const classes = [
    'hexagon',
    sizeClass,
    text.length >= LONG_LEVEL_CHARACTERS ? 'is-long' : '',
    getLevelClass(platform, level),
  ];
  return `<span class="${classes.filter(Boolean).join(' ')}" title="${escapeHtml(level?.label ?? '난이도 없음')}">${escapeHtml(text)}</span>`;
}

/** 표 안에 놓는 난이도 칸. */
function buildLevelBadgeHtml(platform, problem) {
  const level = findProblemLevel(platform, problem);
  return `<span class="tier-badge ${getLevelClass(platform, level)}" title="${escapeHtml(level?.label ?? '난이도 없음')}">${escapeHtml(level?.short ?? UNKNOWN_LEVEL_TEXT)}</span>`;
}

// 난이도 선택지 [{value, label}] — 추천·문제 탭의 범위 드롭다운이 쓴다.
function getLevelItems(platform) {
  return getLevels(platform).map(level => ({
    value: level.value,
    label: level.label,
  }));
}

const findEfficiency = key =>
  APPLICATION_METADATA.efficiencies.find(efficiency => efficiency.key === key);

/** 판정 색 클래스. 모르는 판정이면 빈 문자열이다. */
function getEfficiencyClass(efficiency) {
  return findEfficiency(efficiency) ? `efficiency-${efficiency}` : '';
}

/** 판정 이름. 모르는 판정이면 키를 그대로 돌려준다. */
function getEfficiencyLabel(efficiency) {
  return findEfficiency(efficiency)?.label ?? efficiency;
}

/** 판정 글자. 표에서는 굵은 글자(efficiency-text), 목록에서는 옅은 칸(efficiency-label)으로 보인다. */
function buildEfficiencyHtml(efficiency, shapeClass = 'efficiency-text') {
  return `<span class="${shapeClass} ${getEfficiencyClass(efficiency)}">${escapeHtml(getEfficiencyLabel(efficiency))}</span>`;
}

function getProblemLabel(problem) {
  return getPlatformSpecification(problem.platform).getProblemLabel(problem);
}

/** 사이트 이름과 문제 번호 — "백준 1916". */
function getProblemName(problem) {
  return `${getPlatformLabel(problem.platform)} ${getProblemLabel(problem)}`;
}

/** 문제 표의 줄과 문제 카드, 담기 버튼(bindSaveButtons)이 읽는 data 속성. */
function buildProblemAttributes(platform, problem) {
  const tierName =
    problem.tier_name || findProblemLevel(platform, problem)?.label || '';
  return `data-platform="${escapeHtml(platform)}" data-reference="${escapeHtml(problem.problem_reference)}" data-title="${escapeHtml(problem.title || '')}" data-tier="${escapeHtml(tierName)}"`;
}

function getCodeforcesProblemUrl(reference) {
  const match = String(reference || '')
    .replace(/[^0-9A-Za-z]/g, '')
    .match(/^(\d+)([A-Za-z][A-Za-z0-9]*)$/);
  if (!match) return '';
  const [, contestId, index] = match;
  const section = Number(contestId) >= FIRST_GYM_CONTEST_ID ? 'gym' : 'contest';
  return `https://codeforces.com/${section}/${contestId}/problem/${index.toUpperCase()}`;
}

function getProblemUrl(problem) {
  // href 에 들어가므로 http(s) 만 통과시킨다 — escapeHtml 은 `javascript:` 를 막지 못한다.
  if (/^https?:\/\//i.test(problem.problem_url || '')) {
    return problem.problem_url;
  }
  return getPlatformSpecification(problem.platform).getProblemUrl(problem);
}
