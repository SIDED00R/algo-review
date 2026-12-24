// 서버(application_metadata.py)가 페이지에 실어 보낸 선택지·등급표·난이도 범위. 화면 코드는 이 목록을 다시 적지 않는다.
// 다른 모듈보다 먼저 로드한다 — 이 표를 로드 시점에 읽고, 에디터는 선택칸 값도 읽는다.
const APPLICATION_METADATA = JSON.parse(
  document.getElementById('app-meta').textContent
);

// 선택칸 이름(data-options) → [선택지, 기본값]. 기본값이 null 이면 첫 항목이다.
const SELECT_SOURCES = {
  platforms: () => [getPlatformItems(), APPLICATION_METADATA.default_platform],
  'platform-filter': () => [
    [{value: '', label: '모든 사이트'}].concat(getPlatformItems()),
    null,
  ],
  // 빈 값은 '자동 감지'다 — 코드에서 언어를 추론한다(language-detection.js detectLanguage).
  'review-languages': () => [
    APPLICATION_METADATA.review_languages.concat([
      {value: '', label: '자동 감지'},
    ]),
    APPLICATION_METADATA.default_review_language,
  ],
  // SQL 전용 언어는 숨겨 두고 SQL 을 받는 플랫폼의 문제를 열 때만 보인다(problem-modal.js).
  'run-languages': () => [
    APPLICATION_METADATA.run_languages.map(language => ({
      ...language,
      hidden: language.sql_only,
    })),
    null,
  ],
  'run-languages-without-sql': () => [
    APPLICATION_METADATA.run_languages.filter(language => !language.sql_only),
    null,
  ],
  'codeforces-import-counts': () =>
    buildCountItems(
      APPLICATION_METADATA.import_counts.codeforces,
      count => `최근 ${count}개`
    ),
  'leetcode-import-counts': () =>
    buildCountItems(
      APPLICATION_METADATA.import_counts.leetcode,
      count => `최근 ${count}개`
    ),
  'page-sizes': () =>
    buildCountItems(APPLICATION_METADATA.page_sizes, count => `${count}개`),
  // 라벨의 '(백준)' — 이 그룹을 고르면 백준 문제만 나온다(api-requests.js getTierGroupParameters).
  'tier-filter': () => [
    [{value: '', label: '모든 난이도'}].concat(
      getTierFilterGroups().map(group => ({
        value: group.key,
        label: `${group.name} (백준)`,
      }))
    ),
    null,
  ],
  'problem-statuses': () => [APPLICATION_METADATA.problem_statuses, null],
  'review-sorts': () => [APPLICATION_METADATA.review_sorts, null],
  'import-sorts': () => [APPLICATION_METADATA.import_sorts, null],
};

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

function getRunLanguageLabel(value) {
  return (
    APPLICATION_METADATA.run_languages.find(
      language => language.value === value
    )?.label || value
  );
}

function isSqlRunLanguage(value) {
  return APPLICATION_METADATA.run_languages.some(
    language => language.value === value && language.sql_only
  );
}

/** 기록 탭과 가져온 문제 표의 난이도 필터 그룹 — 백준 티어 그룹 + 난이도 없음. */
function getTierFilterGroups() {
  return getLevelGroups('boj').concat([APPLICATION_METADATA.unrated_group]);
}

function buildCountItems({options, default: fallback}, formatLabel) {
  return [
    options.map(count => ({value: count, label: formatLabel(count)})),
    fallback,
  ];
}

/** root 아래의 data-options 선택칸을 모두 채운다. 화면이 나중에 그리는 선택칸(가져온 문제 표의 필터, 언어별 풀이의 언어)도 이걸 부른다. */
function fillDataOptions(root) {
  root.querySelectorAll('select[data-options]').forEach(select => {
    const [items, selected] = SELECT_SOURCES[select.dataset.options]();
    fillSelect(select, items, selected);
  });
}

/** 플랫폼 탭 버튼. attributeName 은 버튼의 data-* 이름(예: 'report-platform' → data-report-platform). */
function renderPlatformToggle(container, attributeName, activePlatform) {
  container.replaceChildren(
    ...APPLICATION_METADATA.platforms.map(platform => {
      const isActive = platform.id === activePlatform;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `tab${isActive ? ' active' : ''}`;
      button.setAttribute(`data-${attributeName}`, platform.id);
      button.setAttribute('aria-pressed', String(isActive));
      button.textContent = platform.label;
      return button;
    })
  );
}

fillDataOptions(document);
// 통계·리포트는 data-platform-default="statistics" 로 통계용 기본 플랫폼을 쓴다.
document.querySelectorAll('[data-platform-toggle]').forEach(container => {
  const activePlatform =
    container.dataset.platformDefault === 'statistics'
      ? APPLICATION_METADATA.default_statistics_platform
      : APPLICATION_METADATA.default_platform;
  renderPlatformToggle(
    container,
    container.dataset.platformToggle,
    activePlatform
  );
});
