// 문제·리뷰를 화면에 그리는 규칙 — 플랫폼 표, 난이도 육각형과 칸, 문제 이름·URL, 효율 판정 이름.
// 티어 그룹·등급·난이도의 이름과 구간은 서버가 보낸 APPLICATION_METADATA(application-metadata.js)에서 읽는다.
// 난이도 색 클래스는 그룹 key 에 플랫폼 접두어를 붙인 것이다 — 클래스(.tier-*·.cf-*·.lc-*)는 components.css,
// 색 변수(--tier-*·--cf-*·--lc-*)는 tokens.css 에 있어 새 그룹 key 는 두 파일에 다 넣는다.

const getPlatformLabel = id =>
  APPLICATION_METADATA.platforms.find(platform => platform.id === id)?.label ||
  id;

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

// 플랫폼 표 — 약칭·문제 번호 입력 규약·URL·난이도 해석·인앱 뷰어 주소를 한 곳에 둔다.
// 렌더 지점은 `platform === 'codeforces'` 로 갈리지 않고 이 표를 읽는다. 없는 플랫폼은
// throw 한다 — else 로 BOJ 에 떨어지면 새 플랫폼이 boj.kr 링크와 BOJ 티어 배지로 조용히 그려진다.
// 이름·난이도 선택지·기본 범위·등급 구간은 서버 표(APPLICATION_METADATA)에서 온다. 여기에는 화면 규약만 둔다.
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
    // 서버 라벨(TIER_NAMES[int(avg)])과 같은 내림이어야 배지 색과 글자가 맞는다.
    roundAverageTier: average => Math.floor(average),
    getProblemLabel: problem =>
      String(problem.problem_id ?? problem.problem_reference ?? ''),
    getProblemUrl: problem =>
      `https://boj.kr/${problem.problem_id ?? problem.problem_reference}`,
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
    levelClassPrefix: 'cf-',
    referenceField: 'problem_reference',
    placeholder: '예) 4A 또는 4/A',
    help: 'Codeforces: contestId + index 형식. 예) 4A, 4/A',
    referencePattern: /^\d+\s*[-/_ ]?\s*[a-z][a-z0-9]*$/i,
    averageLabel: '평균 레이팅',
    roundAverageTier: average => Math.floor(average),
    getProblemLabel: problem => problem.problem_reference,
    // 파싱 실패 시에도 BOJ 로 흘려보내지 않는다.
    getProblemUrl: problem =>
      getCodeforcesProblemUrl(problem.problem_reference) ||
      'https://codeforces.com/problemset',
    // 리뷰의 tier 는 항상 0 이고 레이팅은 이름("Codeforces 1400")에 있다. 평균은 100 단위가 아니라 눈금에 없다.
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
    getViewerUrl: reference => `/api/problem/cf/${reference}`,
    supportsSql: false,
  },
  leetcode: {
    label: getPlatformLabel('leetcode'),
    shortLabel: 'LC',
    levelClassPrefix: 'lc-',
    referenceField: 'problem_reference',
    placeholder: '예) 175, two-sum 또는 문제 URL',
    help: 'LeetCode: 번호, slug, 문제 URL 중 하나. 예) 175, two-sum',
    // 하이픈 없는 slug(triangle)는 제목 검색과 구분되지 않아 뺀다.
    referencePattern:
      /^(?:\d+|[a-z0-9]+(?:-[a-z0-9]+)+|https?:\/\/(?:www\.)?leetcode\.(?:com|cn)\/problems\/\S+)$/i,
    averageLabel: '평균 난이도',
    // 서버 라벨(get_leetcode_difficulty_label(int(average + 0.5)))과 같은 half-up 반올림 — 2.5 는 양쪽 다 Hard 다.
    roundAverageTier: average => Math.round(average),
    // problem_reference 는 slug 라 화면에는 번호를 쓴다. 번호가 없는 행(뷰어에서 넘어온 폼)은 slug 다.
    getProblemLabel: problem =>
      String(problem.problem_id || problem.problem_reference || ''),
    getProblemUrl: problem =>
      `https://leetcode.com/problems/${encodeURIComponent(problem.problem_reference)}/`,
    findLevel: problem =>
      findLevel('leetcode', problem.tier) ||
      findLevelByName('leetcode', problem.tier_name),
    getViewerUrl: slug => `/api/problem/lc/${encodeURIComponent(slug)}`,
    supportsSql: true,
  },
};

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

const LONG_LEVEL_LENGTH = 4;
const UNKNOWN_LEVEL_TEXT = '–';

/** 난이도 육각형. sizeClass 는 hexagon-sm·hexagon-lg·hexagon-xl 중 하나이고 비우면 기본 크기다. */
function buildHexagonHtml(platform, problem, sizeClass = '') {
  const level = findProblemLevel(platform, problem);
  const text = level?.short ?? UNKNOWN_LEVEL_TEXT;
  const classes = [
    'hexagon',
    sizeClass,
    text.length >= LONG_LEVEL_LENGTH ? 'is-long' : '',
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

// 효율 판정 키·이름은 서버 표(APPLICATION_METADATA.efficiencies)에서 온다. PENDING_EFFICIENCY 는 리뷰 없이 등록한 행의 마커다.
const PENDING_EFFICIENCY = APPLICATION_METADATA.pending_efficiency;
const findEfficiency = key =>
  APPLICATION_METADATA.efficiencies.find(efficiency => efficiency.key === key);

function getEfficiencyClass(efficiency) {
  return findEfficiency(efficiency) ? `eff-${efficiency}` : '';
}

function getEfficiencyLabel(efficiency) {
  return findEfficiency(efficiency)?.label ?? efficiency;
}

/** 판정 글자. 표에서는 굵은 글자(eff-text), 목록에서는 옅은 칸(eff-label)으로 보인다. */
function buildEfficiencyHtml(efficiency, shapeClass = 'eff-text') {
  return `<span class="${shapeClass} ${getEfficiencyClass(efficiency)}">${escapeHtml(getEfficiencyLabel(efficiency))}</span>`;
}

function getProblemLabel(problem) {
  return getPlatformSpecification(problem.platform).getProblemLabel(problem);
}

/** 사이트 이름과 문제 번호 — "백준 1916". */
function getProblemName(problem) {
  return `${getPlatformLabel(problem.platform)} ${getProblemLabel(problem)}`;
}

/** 문제를 여는 요소(bindProblemClicks)와 담기 버튼(bindSaveButtons)이 읽는 data 속성. */
function buildProblemAttributes(platform, problem) {
  const tierName =
    problem.tier_name || findProblemLevel(platform, problem)?.label || '';
  return `data-platform="${escapeHtml(platform)}" data-ref="${escapeHtml(problem.problem_reference)}" data-title="${escapeHtml(problem.title || '')}" data-tier="${escapeHtml(tierName)}"`;
}

function getCodeforcesProblemUrl(reference) {
  const match = String(reference || '')
    .replace(/[^0-9A-Za-z]/g, '')
    .match(/^(\d+)([A-Za-z][A-Za-z0-9]*)$/);
  return match
    ? `https://codeforces.com/problemset/problem/${match[1]}/${match[2].toUpperCase()}`
    : '';
}

function getProblemUrl(problem) {
  // href 에 들어가므로 http(s) 만 통과시킨다 — escapeHtml 은 `javascript:` 를 막지 못한다.
  if (/^https?:\/\//i.test(problem.problem_url || ''))
    return problem.problem_url;
  return getPlatformSpecification(problem.platform).getProblemUrl(problem);
}
