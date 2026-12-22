// 테마별 문제 탭 — 플랫폼 토글 + 테마 여러 개 선택(합집합) + 난이도 범위 + 3계층 캐시(메모리/localStorage/서버).
let themesPlatform = APPLICATION_METADATA.default_platform;
const themeLists = {}; // platform → [{id, label}] — 테마 목록은 플랫폼마다 다르다(SQL 은 LeetCode 뿐)
const themeState = {}; // platform → {selected: Set|null, min, max}
const themeProblemsCache = new Map(); // 쿼리 키 → 테마 문제 응답

const LOCAL_STORAGE_LIST_TTL_MILLISECONDS = 24 * 60 * 60 * 1000;
const LOCAL_STORAGE_PROBLEMS_TTL_MILLISECONDS = 30 * 60 * 1000;

async function ensureThemeList() {
  const platform = themesPlatform;
  if (themeLists[platform]) return themeLists[platform];
  const storageKey = `themes:list:v2:${platform}`;
  const cached = readLocalStorage(
    storageKey,
    LOCAL_STORAGE_LIST_TTL_MILLISECONDS
  );
  if (cached) {
    themeLists[platform] = cached;
    return cached;
  }
  const data = await fetchJsonOk(
    `/api/themes?platform=${encodeURIComponent(platform)}`,
    undefined,
    '테마 목록 로딩 실패'
  );
  themeLists[platform] = data.themes || [];
  writeLocalStorage(storageKey, themeLists[platform]);
  return themeLists[platform];
}

// 플랫폼마다 마지막으로 고른 테마·범위를 기억한다. 저장된 범위가 선택지에 없으면(표가 바뀐 배포) 기본값으로 둔다.
function getThemeState(platform) {
  if (themeState[platform]) return themeState[platform];
  const values = getLevels(platform).map(level => level.value);
  const saved = readLocalStorage(`themes:prefs:v1:${platform}`, Infinity);
  const isValid =
    saved &&
    values.includes(saved.min) &&
    values.includes(saved.max) &&
    saved.min <= saved.max;
  const [defaultMin, defaultMax] = APPLICATION_METADATA.default_range[platform];
  themeState[platform] = {
    // null = 저장된 선택이 없다 — 목록을 받은 뒤 첫 테마를 켠다.
    selected: Array.isArray(saved?.themes) ? new Set(saved.themes) : null,
    min: isValid ? saved.min : defaultMin,
    max: isValid ? saved.max : defaultMax,
  };
  return themeState[platform];
}

function saveThemeState() {
  const state = getThemeState(themesPlatform);
  writeLocalStorage(`themes:prefs:v1:${themesPlatform}`, {
    themes: [...state.selected],
    min: state.min,
    max: state.max,
  });
}

// 지금 보여 줄 쿼리. 테마는 목록 순서로 보낸다 — 같은 선택이면 같은 키·같은 응답 순서다.
function buildThemeQuery(list) {
  const platform = themesPlatform;
  const state = getThemeState(platform);
  if (state.selected === null)
    state.selected = new Set(list.length ? [list[0].id] : []);
  const themeIds = list
    .filter(theme => state.selected.has(theme.id))
    .map(theme => theme.id);
  return {
    platform,
    themeIds,
    min: state.min,
    max: state.max,
    key: `${platform}|${themeIds.join(',')}|${state.min}-${state.max}`,
  };
}

async function loadThemes() {
  const result = document.getElementById('themes-result');
  // 세대를 올려 진행 중인 앞 플랫폼의 문제 요청이 늦게 와도 그리지 않게 한다.
  const token = ++themeToken;
  // 목록을 받는 동안 앞 플랫폼의 칩·선택지·새로고침 버튼이 살아 있으면, 그 클릭이 새 플랫폼 상태를
  // 건드린다(선택이 아직 null 이라 TypeError, 없는 선택지 값이 0 으로 읽혀 400, 빈 목록으로 선택이 비워짐).
  // 받을 때까지 비우고 잠근다.
  result.innerHTML = '';
  setThemeCount(null);
  document.getElementById('themes-chips').innerHTML = '';
  for (const id of ['themes-min', 'themes-max', 'themes-refresh-btn'])
    document.getElementById(id).disabled = true;
  let list;
  try {
    list = await ensureThemeList();
  } catch (e) {
    if (token !== themeToken) return;
    showError(result, e.message);
    return;
  }
  if (token !== themeToken) return; // 기다리는 사이 다시 불렸다 — 뒤 호출이 그린다
  buildThemeQuery(list); // 저장된 선택이 없으면 첫 테마를 켠다
  renderThemeChips(list);
  renderThemeRange();
  loadThemeProblems();
}

function renderThemeChips(list) {
  const state = getThemeState(themesPlatform);
  const box = document.getElementById('themes-chips');
  box.innerHTML = list
    .map(theme => {
      const isSelected = state.selected.has(theme.id);
      return `<button type="button" class="theme-chip${isSelected ? ' active' : ''}" aria-pressed="${isSelected}" data-theme-id="${escapeHtml(theme.id)}">${escapeHtml(theme.label)}</button>`;
    })
    .join('');
  box.querySelectorAll('.theme-chip').forEach(button => {
    button.addEventListener('click', () => toggleTheme(button));
  });
}

function toggleTheme(button) {
  const state = getThemeState(themesPlatform);
  const id = button.dataset.themeId;
  if (state.selected.has(id)) state.selected.delete(id);
  else state.selected.add(id);
  const isSelected = state.selected.has(id);
  button.classList.toggle('active', isSelected);
  button.setAttribute('aria-pressed', String(isSelected));
  saveThemeState();
  loadThemeProblems();
}

function renderThemeRange() {
  const state = getThemeState(themesPlatform);
  for (const [id, value] of [
    ['themes-min', state.min],
    ['themes-max', state.max],
  ]) {
    const select = document.getElementById(id);
    fillSelect(select, getLevelItems(themesPlatform), value);
    select.disabled = false;
  }
  document.getElementById('themes-refresh-btn').disabled = false;
}

// 최소가 최대를 넘으면 반대쪽을 끌어 맞춘다 — 빈 범위(서버 400)를 만들지 않는다.
function changeThemeRange(which, value) {
  const state = getThemeState(themesPlatform);
  state[which] = value;
  if (state.min > state.max) {
    if (which === 'min') state.max = state.min;
    else state.min = state.max;
    document.getElementById('themes-min').value = String(state.min);
    document.getElementById('themes-max').value = String(state.max);
  }
  saveThemeState();
  loadThemeProblems();
}

document
  .getElementById('themes-min')
  .addEventListener('change', event =>
    changeThemeRange('min', Number(event.target.value))
  );
document
  .getElementById('themes-max')
  .addEventListener('change', event =>
    changeThemeRange('max', Number(event.target.value))
  );

async function fetchThemeProblems(query) {
  const parameters = new URLSearchParams({
    platform: query.platform,
    themes: query.themeIds.join(','),
    min: String(query.min),
    max: String(query.max),
  });
  return fetchJsonOk(
    `/api/themes/problems?${parameters}`,
    undefined,
    '문제 로딩 실패'
  );
}

// localStorage 에는 플랫폼마다 마지막 쿼리 하나만 둔다 — 조합마다 키를 만들면 저장소가 끝없이 는다.
function getProblemsStorageKey(platform) {
  return `themes:problems:v4:${platform}`;
}

function cacheThemeProblems(query, data) {
  // 실패 응답(error 필드)은 캐시하지 않는다 — 다음 시도에서 다시 서버로.
  if (data.error) return;
  themeProblemsCache.set(query.key, data);
  writeLocalStorage(getProblemsStorageKey(query.platform), {
    key: query.key,
    data,
  });
}

function findCachedThemeProblems(query) {
  const memoryEntry = themeProblemsCache.get(query.key);
  if (memoryEntry) return memoryEntry;
  const storedEntry = readLocalStorage(
    getProblemsStorageKey(query.platform),
    LOCAL_STORAGE_PROBLEMS_TTL_MILLISECONDS
  );
  if (storedEntry && storedEntry.key === query.key) {
    themeProblemsCache.set(query.key, storedEntry.data);
    return storedEntry.data;
  }
  return null;
}

// 요청 세대 토큰 — 테마를 켠 직후 범위를 바꾸거나 플랫폼을 바꾸면 앞 요청의 늦은 응답이 뒤 화면을 덮는다
// (problem-modal.js 와 같은 규약). loadThemes·loadThemeProblems 가 함께 쓴다.
let themeToken = 0;

async function loadThemeProblems({force = false} = {}) {
  const result = document.getElementById('themes-result');
  const token = ++themeToken;
  const query = buildThemeQuery(themeLists[themesPlatform] || []);
  if (query.themeIds.length === 0) {
    setThemeCount(null);
    result.innerHTML =
      '<div class="alert alert-info">테마를 하나 이상 선택하세요.</div>';
    return;
  }

  if (!force) {
    const cached = findCachedThemeProblems(query);
    if (cached) {
      renderThemeProblems(result, cached);
      return;
    }
  }

  setThemeCount(null);
  result.innerHTML =
    '<div class="alert alert-info"><span class="spinner"></span> 문제를 불러오는 중입니다...</div>';
  try {
    const data = await fetchThemeProblems(query);
    // 캐시는 키가 있어 늦은 응답이어도 안전하다 — 렌더만 막는다.
    cacheThemeProblems(query, data);
    if (token !== themeToken) return;
    renderThemeProblems(result, data);
  } catch (e) {
    if (token !== themeToken) return;
    showError(result, e.message);
  }
}

const formatProblemCount = count => `${count}문제`;

// 개수 표시는 문제 목록이 그려질 때만 보인다 — 로딩·안내·오류 중에는 감춘다. 뽑을 문제가 없으면 뽑기 버튼도 잠근다.
function setThemeCount(count) {
  const counter = document.getElementById('themes-count');
  counter.textContent = count === null ? '' : formatProblemCount(count);
  counter.classList.toggle('hidden', count === null);
  document.getElementById('themes-random-btn').disabled = !count;
}

// 응답은 난이도 오름차순이라 같은 그룹(티어 계열)이 이어 나온다.
function groupProblemsByLevel(platform, problems) {
  const specification = getPlatformSpecification(platform);
  const groups = [];
  for (const problem of problems) {
    const name = getLevelGroupTitle(
      platform,
      specification.getLevelValue(problem)
    );
    const last = groups[groups.length - 1];
    if (last && last.name === name) last.items.push(problem);
    else groups.push({name, items: [problem]});
  }
  return groups;
}

function buildThemeProblemListHtml(data, problems) {
  const themes = data.themes || [];
  const labelById = Object.fromEntries(
    themes.map(theme => [theme.id, theme.label])
  );
  // 테마를 여러 개 켰을 때만 행에 테마 이름을 붙인다 — 하나면 모두 같은 테마다.
  const shouldShowThemeTags = themes.length > 1;
  let html = '<div class="problem-list">';
  for (const group of groupProblemsByLevel(data.platform, problems)) {
    html += `<h3 class="group-strip"><span class="group-strip-name">${escapeHtml(group.name)}</span>
      <span class="group-strip-note">${formatProblemCount(group.items.length)}</span></h3>`;
    for (const problem of group.items) {
      const tagsHtml = shouldShowThemeTags
        ? (problem.themes || [])
            .map(
              id =>
                `<span class="theme-tag">${escapeHtml(labelById[id] || id)}</span>`
            )
            .join('')
        : '';
      html += buildProblemRowHtml(data.platform, problem, {
        tagsHtml,
        sideHtml: buildSaveButtonHtml(problem),
      });
    }
  }
  return `${html}</div>`;
}

/** 고른 테마마다 이 난이도 범위의 대표 문제 중 몇 개를 풀었는지. */
function buildThemeProgressHtml(themes) {
  const rowsHtml = themes
    .filter(theme => theme.total > 0)
    .map(theme => {
      const percent = Math.round((theme.solved / theme.total) * 100);
      return `
      <div class="stat-bar-row">
        <span class="stat-tag-name" title="${escapeHtml(theme.label)}">${escapeHtml(theme.label)}</span>
        <div class="stat-bar-wrap"><div class="stat-bar stat-bar-progress" style="width:${percent}%"></div></div>
        <span class="stat-counts">${theme.total}문제 중 ${theme.solved}문제 풀음</span>
      </div>`;
    })
    .join('');
  return rowsHtml ? `<div class="theme-progress">${rowsHtml}</div>` : '';
}

function renderThemeProblems(container, data) {
  const problems = data.problems || [];
  setThemeCount(data.error ? null : problems.length);
  if (data.error) {
    container.innerHTML = `<div class="alert alert-error">${escapeHtml(data.error)}</div>`;
    return;
  }
  const progressHtml = buildThemeProgressHtml(data.themes || []);
  if (problems.length === 0) {
    container.innerHTML = `${progressHtml}
      <div class="alert alert-info">이 범위에 표시할 문제가 없습니다. 이미 푼 문제는 제외됩니다.</div>`;
    return;
  }
  container.innerHTML =
    progressHtml + buildThemeProblemListHtml(data, problems);
  bindProblemClicks(container);
  bindSaveButtons(container);
}

/** 지금 보이는 목록에서 하나를 무작위로 골라 뷰어로 연다. */
function openRandomThemeProblem() {
  const rows = document.querySelectorAll('#themes-result .problem-row');
  if (!rows.length) return;
  const {platform, ref, title, tier} =
    rows[Math.floor(Math.random() * rows.length)].dataset;
  openProblemModal(platform, ref, title, tier);
}

document
  .getElementById('themes-random-btn')
  .addEventListener('click', openRandomThemeProblem);

document
  .getElementById('themes-refresh-btn')
  .addEventListener('click', () => loadThemeProblems({force: true}));

// 플랫폼 토글 — statistics.js가 문서 전역 [data-platform]을 바인딩하므로 별도 속성(data-themes-platform)을 쓴다.
document
  .querySelectorAll('.btn-toggle[data-themes-platform]')
  .forEach(button => {
    button.addEventListener('click', () => {
      if (button.dataset.themesPlatform === themesPlatform) return;
      document
        .querySelectorAll('.btn-toggle[data-themes-platform]')
        .forEach(toggleButton => {
          toggleButton.classList.remove('active');
          toggleButton.setAttribute('aria-pressed', 'false');
        });
      button.classList.add('active');
      button.setAttribute('aria-pressed', 'true');
      themesPlatform = button.dataset.themesPlatform;
      // 목록·범위 선택지가 플랫폼마다 달라 칩과 드롭다운도 다시 그린다.
      loadThemes();
    });
  });

// 유휴 프리페치 — 접속 직후 기본 플랫폼의 현재 선택을 백그라운드로 받아 탭 진입을 즉시로 만든다.
async function prefetchThemeData() {
  const platform = themesPlatform;
  const list = await ensureThemeList();
  // 기다리는 사이 탭에서 플랫폼을 바꿨으면 앞 플랫폼 목록으로 새 플랫폼 쿼리를 만들게 된다 — 탭 쪽 로딩에 맡긴다.
  if (platform !== themesPlatform) return;
  const query = buildThemeQuery(list);
  if (query.themeIds.length === 0 || findCachedThemeProblems(query)) return;
  cacheThemeProblems(query, await fetchThemeProblems(query));
}

window.addEventListener('load', () => {
  const runWhenIdle = window.requestIdleCallback
    ? callback => requestIdleCallback(callback, {timeout: 5000})
    : callback => setTimeout(callback, 2500);
  runWhenIdle(() => {
    prefetchThemeData().catch(() => {});
  });
});
