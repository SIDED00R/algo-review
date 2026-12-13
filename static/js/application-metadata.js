// 서버(application_metadata.py)가 페이지에 실어 보낸 선택지·등급표·난이도 범위. 화면 코드는 이 목록을 다시 적지 않는다.
// 다른 모듈보다 먼저 로드한다 — 에디터·임시 저장이 로드 시점에 선택칸 값을 읽고 쓴다.
const APPLICATION_METADATA = JSON.parse(
  document.getElementById('app-meta').textContent
);

/** 선택칸(select 요소)을 [{value, label, hidden}] 로 채운다. selected 가 선택지에 없으면 첫 항목이 선택된다. */
function fillSelect(select, items, selected) {
  if (!select) return;
  select.replaceChildren(
    ...items.map(item => {
      const option = new Option(item.label, String(item.value));
      option.hidden = Boolean(item.hidden);
      return option;
    })
  );
  // 없는 값을 대입하면 선택이 비어 버린다(selectedIndex -1) — 있는 값일 때만 고른다.
  if (
    selected !== undefined &&
    selected !== null &&
    items.some(item => String(item.value) === String(selected))
  ) {
    select.value = String(selected);
  }
}

function getPlatformItems() {
  return APPLICATION_METADATA.platforms.map(platform => ({
    value: platform.id,
    label: platform.label,
  }));
}

function getLevels(platform) {
  return APPLICATION_METADATA.levels[platform] || [];
}

function getLevelGroups(platform) {
  return APPLICATION_METADATA.level_groups[platform] || [];
}

function findLevel(platform, value) {
  return (
    getLevels(platform).find(level => level.value === Number(value)) || null
  );
}

/** 값이 속한 난이도 그룹. 구간은 정수 [low, high] 이고 high 가 null 이면 상한이 없다. */
function findLevelGroup(platform, value) {
  const number = Number(value);
  return (
    getLevelGroups(platform).find(
      group =>
        number >= group.low && (group.high === null || number <= group.high)
    ) || null
  );
}

/** 언어 값의 에디터 모드. 목록에 없는 값이면 undefined — 호출부가 기본 모드로 둔다. */
function getLanguageMode(languages, value) {
  return languages.find(language => language.value === value)?.mode;
}

/** 기록 탭 난이도 필터의 그룹 — 백준 티어 그룹 + 난이도 없음. */
function getTierFilterGroups() {
  return getLevelGroups('boj').concat([APPLICATION_METADATA.unrated_group]);
}

function _buildCountItems({options, default: fallback}, formatLabel) {
  return [
    options.map(count => ({value: count, label: formatLabel(count)})),
    fallback,
  ];
}

// 선택칸 이름(data-options) → [선택지, 기본값]. 기본값이 null 이면 첫 항목이다.
const _SELECT_SOURCES = {
  platforms: () => [getPlatformItems(), APPLICATION_METADATA.default_platform],
  'platform-filter': () => [
    [{value: '', label: '전체 플랫폼'}].concat(getPlatformItems()),
    null,
  ],
  // 빈 값은 '자동 감지'다 — 코드에서 언어를 추론한다(language-detection.js detectLanguage).
  'review-languages': () => [
    APPLICATION_METADATA.review_languages.concat([
      {value: '', label: '자동 감지'},
    ]),
    APPLICATION_METADATA.default_review_language,
  ],
  // SQL 전용 언어는 숨겨 두고 SQL 문제를 열 때만 보인다(problem-modal.js).
  'run-languages': () => [
    APPLICATION_METADATA.run_languages.map(language => ({
      ...language,
      hidden: language.sql_only,
    })),
    null,
  ],
  'exec-languages': () => [
    APPLICATION_METADATA.run_languages.filter(language => !language.sql_only),
    null,
  ],
  'cf-import-counts': () =>
    _buildCountItems(
      APPLICATION_METADATA.import_counts.codeforces,
      count => `최근 ${count}개`
    ),
  'lc-import-counts': () =>
    _buildCountItems(
      APPLICATION_METADATA.import_counts.leetcode,
      count => `최근 ${count}개`
    ),
  'page-sizes': () =>
    _buildCountItems(APPLICATION_METADATA.page_sizes, count => `${count}개`),
  // 라벨의 '(백준)' — 난이도 그룹은 BOJ 티어 체계라 CF 행은 어느 그룹에도 속하지 않는다.
  'tier-filter': () => [
    [{value: '', label: '전체 난이도'}].concat(
      getTierFilterGroups().map(group => ({
        value: group.key,
        label: `${group.name} (백준)`,
      }))
    ),
    null,
  ],
  'eff-filter': () => [
    [{value: '', label: '전체 효율'}].concat(
      APPLICATION_METADATA.efficiencies.map(efficiency => ({
        value: efficiency.key,
        label: efficiency.label,
      }))
    ),
    null,
  ],
  'review-sorts': () => [APPLICATION_METADATA.review_sorts, null],
  'import-sorts': () => [APPLICATION_METADATA.import_sorts, null],
};

/** root 아래의 data-options 선택칸을 모두 채운다. 화면이 나중에 그리는 선택칸(기록 탭 필터)도 이걸 부른다. */
function fillDataOptions(root) {
  root.querySelectorAll('select[data-options]').forEach(select => {
    const [items, selected] = _SELECT_SOURCES[select.dataset.options]();
    fillSelect(select, items, selected);
  });
}

/** 플랫폼 세그먼트 버튼. attributeName 은 버튼의 data-* 이름(예: 'themes-platform' → data-themes-platform). */
function renderPlatformToggle(container, attributeName, activePlatform) {
  container.replaceChildren(
    ...APPLICATION_METADATA.platforms.map(platform => {
      const isActive = platform.id === activePlatform;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `btn-toggle${isActive ? ' active' : ''}`;
      button.setAttribute(`data-${attributeName}`, platform.id);
      button.setAttribute('aria-pressed', String(isActive));
      button.textContent = platform.label;
      return button;
    })
  );
}

fillDataOptions(document);
// 통계·리포트는 data-platform-default="stats" 로 통계용 기본 플랫폼을 쓴다.
document.querySelectorAll('[data-platform-toggle]').forEach(container => {
  const activePlatform =
    container.dataset.platformDefault === 'stats'
      ? APPLICATION_METADATA.default_statistics_platform
      : APPLICATION_METADATA.default_platform;
  renderPlatformToggle(
    container,
    container.dataset.platformToggle,
    activePlatform
  );
});
