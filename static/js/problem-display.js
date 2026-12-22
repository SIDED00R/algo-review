// 문제·리뷰를 화면에 그리는 규칙 — 플랫폼 표, 난이도 배지, 문제 번호·URL, 효율 판정 이름, 문제 행.
// 티어 그룹·등급·난이도의 이름과 구간은 서버가 보낸 APPLICATION_METADATA(application-metadata.js)에서 읽는다.
// 배지 색 클래스는 그룹 key 에 플랫폼 접두어를 붙인 것이다 — 클래스(.tier-*·.cf-*·.lc-*)는 components.css,
// 색 변수(--tier-*·--cf-*·--lc-*)는 tokens.css 에 있어 새 그룹 key 는 두 파일에 다 넣는다.

function getTierClass(tier) {
  if (!tier) return '';
  const group = findLevelGroup('boj', tier);
  return group ? `tier-${group.key}` : '';
}

// CF 레이팅 → 등급 색 클래스. 등급 하한보다 낮은 값(레이팅 없음)은 첫 등급이다.
function getCodeforcesRatingClass(rating) {
  const group =
    findLevelGroup('codeforces', rating) || getLevelGroups('codeforces')[0];
  return `cf-${group.key}`;
}

// 약칭 배지의 폭 클래스 — 플랫폼마다 하나다(서버 APPLICATION_METADATA.badge_sizes, 폭은 tokens.css --w-badge-*).
const getBadgeSizeClass = platform =>
  `badge-${APPLICATION_METADATA.badge_sizes[platform]}`;

function buildTierBadgeHtml(className, name) {
  return `<span class="tier-badge ${className}">${name}</span>`;
}

function getLeetcodeDifficultyClass(tier) {
  const level = findLevel('leetcode', tier);
  return level ? `lc-${level.group}` : '';
}

// 난이도 선택지 [{value, label}] — 테마·추천 탭의 범위 드롭다운이 쓴다.
function getLevelItems(platform) {
  return getLevels(platform).map(level => ({
    value: level.value,
    label: level.label,
  }));
}

// 플랫폼 표 — 라벨·문제 번호 입력 규약·URL·난이도 배지·인앱 뷰어 주소를 한 곳에 둔다.
// 렌더 지점은 `platform === 'codeforces'` 로 갈리지 않고 이 표를 읽는다. 없는 플랫폼은
// throw 한다 — else 로 BOJ 에 떨어지면 새 플랫폼이 boj.kr 링크와 BOJ 티어 배지로 조용히 그려진다.
// 이름·난이도 선택지·기본 범위·등급 구간은 서버 표(APPLICATION_METADATA)에서 온다. 여기에는 화면 규약만 둔다.
const getPlatformLabel = id =>
  APPLICATION_METADATA.platforms.find(platform => platform.id === id)?.label ||
  id;

/** 문제 하나의 난이도 그룹 제목. CF 는 레이팅(rating), 나머지는 tier 로 묶는다. */
function getLevelGroupTitle(platform, value) {
  const group = findLevelGroup(platform, value);
  if (!group) return '';
  return getPlatformSpecification(platform).formatGroupTitle(group);
}

/** 카드의 data-tier 이름("Silver IV"·"Gold"·"LeetCode Easy")이 가리키는 난이도 그룹. 대소문자는 가리지 않는다. */
function findLevelGroupByName(platform, tierName) {
  const name = String(tierName)
    .replace(/^LeetCode\s+/i, '')
    .split(' ')[0]
    .toLowerCase();
  return (
    getLevelGroups(platform).find(group => group.name.toLowerCase() === name) ||
    null
  );
}

// referencePattern 은 ⌘K 입력이 그 플랫폼의 문제 번호인지 고르는 데 쓴다. 맞는 번호인지는 서버가 판정한다.
const PLATFORMS = {
  boj: {
    label: getPlatformLabel('boj'),
    referenceField: 'problem_id',
    placeholder: '예) 1000',
    help: '백준: 숫자만 입력하세요. 예) 1000',
    referencePattern: /^\d+$/,
    averageLabel: '평균 레벨',
    averageMonospace: false,
    // 서버 라벨(TIER_NAMES[int(avg)])과 같은 내림이어야 배지 색과 글자가 맞는다.
    roundAverageTier: average => Math.floor(average),
    getProblemLabel: problem =>
      String(problem.problem_id ?? problem.problem_reference ?? ''),
    getProblemUrl: problem =>
      `https://boj.kr/${problem.problem_id ?? problem.problem_reference}`,
    getDifficultyClass: tier => getTierClass(tier),
    getViewerUrl: reference =>
      `/api/problem/boj/${encodeURIComponent(reference)}`,
    // 카드의 data-tier 는 "Silver IV" 같은 티어 이름이다. 배지 색은 그룹(첫 단어)으로 정해진다.
    getViewerBadgeClass: tierName => {
      const group = findLevelGroupByName('boj', tierName);
      return group ? `tier-${group.key}` : '';
    },
    supportsSql: false,
    getLevelValue: problem => problem.tier,
    formatGroupTitle: group => group.label,
  },
  codeforces: {
    label: getPlatformLabel('codeforces'),
    referenceField: 'problem_reference',
    placeholder: '예) 4A 또는 4/A',
    help: 'Codeforces: contestId + index 형식. 예) 4A, 4/A',
    referencePattern: /^\d+\s*[-/_ ]?\s*[a-z][a-z0-9]*$/i,
    averageLabel: '평균 레이팅',
    averageMonospace: true,
    roundAverageTier: average => Math.floor(average),
    getProblemLabel: problem => problem.problem_reference,
    // 파싱 실패 시에도 BOJ 로 흘려보내지 않는다.
    getProblemUrl: problem =>
      getCodeforcesProblemUrl(problem.problem_reference) ||
      'https://codeforces.com/problemset',
    // 서버가 CF 리뷰의 tier 를 항상 0 으로 준다 — 배지에 색이 없다.
    getDifficultyClass: () => '',
    getViewerUrl: reference => `/api/problem/cf/${reference}`,
    getViewerBadgeClass: tierName =>
      getCodeforcesRatingClass(Number(String(tierName).replace(/[^0-9]/g, ''))),
    supportsSql: false,
    getLevelValue: problem => problem.rating,
    // 등급 이름만으로는 구간이 안 보여 범위를 붙인다.
    formatGroupTitle: group =>
      `${group.label} · ${group.low}${group.high === null ? '+' : `–${group.high}`}`,
  },
  leetcode: {
    label: getPlatformLabel('leetcode'),
    referenceField: 'problem_reference',
    placeholder: '예) 175, two-sum 또는 문제 URL',
    help: 'LeetCode: 번호, slug, 문제 URL 중 하나. 예) 175, two-sum',
    // 하이픈 없는 slug(triangle)는 명령 이름 검색과 구분되지 않아 뺀다.
    referencePattern:
      /^(?:\d+|[a-z0-9]+(?:-[a-z0-9]+)+|https?:\/\/(?:www\.)?leetcode\.(?:com|cn)\/problems\/\S+)$/i,
    averageLabel: '평균 난이도',
    averageMonospace: false,
    // 서버 라벨(get_leetcode_difficulty_label(int(average + 0.5)))과 같은 half-up 반올림 — 2.5 는 양쪽 다 Hard 다.
    roundAverageTier: average => Math.round(average),
    // problem_reference 는 slug 라 화면에는 번호를 쓴다. 번호가 없는 행(뷰어에서 넘어온 폼)은 slug 다.
    getProblemLabel: problem =>
      String(problem.problem_id || problem.problem_reference || ''),
    getProblemUrl: problem =>
      `https://leetcode.com/problems/${encodeURIComponent(problem.problem_reference)}/`,
    getDifficultyClass: tier => getLeetcodeDifficultyClass(tier),
    getViewerUrl: slug => `/api/problem/lc/${encodeURIComponent(slug)}`,
    // 카드의 data-tier 는 "Easy" 또는 "LeetCode Easy" 다.
    getViewerBadgeClass: tierName => {
      const group = findLevelGroupByName('leetcode', tierName);
      return group ? `lc-${group.key}` : '';
    },
    supportsSql: true,
    getLevelValue: problem => problem.tier,
    formatGroupTitle: group => group.label,
  },
};

function getPlatformSpecification(platform) {
  const specification = PLATFORMS[platform || 'boj'];
  if (!specification) throw new Error(`지원하지 않는 플랫폼: ${platform}`);
  return specification;
}

function getDifficultyClass(platform, tier) {
  return getPlatformSpecification(platform).getDifficultyClass(tier);
}

// 효율 판정 키·이름은 서버 표(APPLICATION_METADATA.efficiencies)에서 온다. PENDING_EFFICIENCY 는 리뷰 없이 등록한 행의 마커다.
const PENDING_EFFICIENCY = APPLICATION_METADATA.pending_efficiency;
const findEfficiency = key =>
  APPLICATION_METADATA.efficiencies.find(efficiency => efficiency.key === key);

function getEfficiencyClass(efficiency) {
  return findEfficiency(efficiency) ? `eff-${efficiency}` : '';
}

function getEfficiencyLabel(efficiency) {
  const found = findEfficiency(efficiency);
  return found ? `${found.mark} ${found.label}` : efficiency;
}

function getProblemLabel(problem) {
  return getPlatformSpecification(problem.platform).getProblemLabel(problem);
}

/** 추천·테마 문제 목록의 행 하나 — 약칭 배지 · 제목 · #번호 · (tagsHtml) 테마 라벨 · (sideHtml) 버튼.
 *  누르면 인앱 뷰어로 연다. problem 은 서버 문제 dict 다. id 는 플랫폼 식별자(BOJ 번호·CF ref·LC slug)이고,
 *  CF 문제는 rating 을 갖는다. */
function buildProblemRowHtml(
  platform,
  problem,
  {tagsHtml = '', sideHtml = ''} = {}
) {
  const level = findLevel(
    platform,
    getPlatformSpecification(platform).getLevelValue(problem)
  );
  // CF 는 레이팅으로 색이 갈린다 — 표의 getDifficultyClass 는 리뷰(tier 0)용이라 색이 없다.
  const badgeClass =
    problem.rating !== undefined && problem.rating !== null
      ? getCodeforcesRatingClass(problem.rating)
      : getDifficultyClass(platform, problem.tier);
  const tierName = problem.tier_name || `*${problem.rating}`;
  const label = getProblemLabel({
    platform,
    problem_id: problem.problem_id,
    problem_reference: String(problem.id),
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
      ${tagsHtml ? `<span class="problem-row-tags">${tagsHtml}</span>` : ''}
      ${sideHtml ? `<span class="problem-row-side">${sideHtml}</span>` : ''}
    </div>`;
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
