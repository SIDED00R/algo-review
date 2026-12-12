// 테마별 문제 탭 — 플랫폼 토글 + 테마 여러 개 선택(합집합) + 난이도 범위 + 3계층 캐시(메모리/localStorage/서버).
let themesPlatform = 'codeforces';
const _themeLists = {};                   // platform → [{id, label}] — 테마 목록은 플랫폼마다 다르다(SQL 은 LeetCode 뿐)
const _themeState = {};                   // platform → {selected: Set|null, min, max}
const _themeProblemsCache = new Map();    // 쿼리 키 → 테마 문제 응답

const _LS_LIST_TTL_MS = 24 * 60 * 60 * 1000;
const _LS_PROBLEMS_TTL_MS = 30 * 60 * 1000;

function _lsGet(key, ttlMs) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const { savedAt, data } = JSON.parse(raw);
    // savedAt 이 없으면 `Date.now() - undefined` 가 NaN 이고 `NaN > ttl` 은 false 라
    // 손상된 항목이 영원히 신선으로 판정된다.
    if (typeof savedAt !== 'number') return null;
    return (Date.now() - savedAt > ttlMs) ? null : data;
  } catch { return null; }
}

function _lsSet(key, data) {
  try {
    localStorage.setItem(key, JSON.stringify({ savedAt: Date.now(), data }));
  } catch { /* 프라이빗 모드/용량 초과 시 무시 — 메모리 캐시만으로 동작 */ }
}

async function ensureThemeList() {
  const platform = themesPlatform;
  if (_themeLists[platform]) return _themeLists[platform];
  const lsKey = `themes:list:v2:${platform}`;
  const cached = _lsGet(lsKey, _LS_LIST_TTL_MS);
  if (cached) { _themeLists[platform] = cached; return cached; }
  const data = await fetchJsonOk(`/api/themes?platform=${encodeURIComponent(platform)}`, undefined, '테마 목록 로딩 실패');
  _themeLists[platform] = data.themes || [];
  _lsSet(lsKey, _themeLists[platform]);
  return _themeLists[platform];
}

// 플랫폼마다 마지막으로 고른 테마·범위를 기억한다. 저장된 범위가 선택지에 없으면(표가 바뀐 배포) 기본값으로 둔다.
function _themeStateFor(platform) {
  if (_themeState[platform]) return _themeState[platform];
  const spec = platformSpec(platform);
  const values = spec.levelOptions().map(([v]) => v);
  const saved = _lsGet(`themes:prefs:v1:${platform}`, Infinity);
  const valid = saved && values.includes(saved.min) && values.includes(saved.max) && saved.min <= saved.max;
  _themeState[platform] = {
    // null = 저장된 선택이 없다 — 목록을 받은 뒤 첫 테마를 켠다.
    selected: Array.isArray(saved?.themes) ? new Set(saved.themes) : null,
    min: valid ? saved.min : spec.defaultRange[0],
    max: valid ? saved.max : spec.defaultRange[1],
  };
  return _themeState[platform];
}

function _saveThemeState() {
  const st = _themeStateFor(themesPlatform);
  _lsSet(`themes:prefs:v1:${themesPlatform}`, { themes: [...st.selected], min: st.min, max: st.max });
}

// 지금 보여 줄 쿼리. 테마는 목록 순서로 보낸다 — 같은 선택이면 같은 키·같은 응답 순서다.
function _currentThemeQuery(list) {
  const platform = themesPlatform;
  const st = _themeStateFor(platform);
  if (st.selected === null) st.selected = new Set(list.length ? [list[0].id] : []);
  const themeIds = list.filter(t => st.selected.has(t.id)).map(t => t.id);
  return { platform, themeIds, min: st.min, max: st.max, key: `${platform}|${themeIds.join(',')}|${st.min}-${st.max}` };
}

async function loadThemes() {
  const result = document.getElementById('themes-result');
  // 세대를 올려 진행 중인 앞 플랫폼의 문제 요청이 늦게 와도 그리지 않게 한다.
  const token = ++_themeToken;
  // 목록을 받는 동안 앞 플랫폼의 칩·선택지·결과(새로고침 버튼)가 남아 있으면, 그 클릭이 새 플랫폼 상태를
  // 건드린다(선택이 아직 null 이라 TypeError, 없는 선택지 값이 0 으로 읽혀 400, 빈 목록으로 선택이 비워짐).
  // 받을 때까지 비우고 잠근다.
  result.innerHTML = '';
  document.getElementById('themes-chips').innerHTML = '';
  for (const id of ['themes-min', 'themes-max']) document.getElementById(id).disabled = true;
  let list;
  try {
    list = await ensureThemeList();
  } catch (e) {
    if (token !== _themeToken) return;
    showError(result, e.message);
    return;
  }
  if (token !== _themeToken) return;   // 기다리는 사이 다시 불렸다 — 뒤 호출이 그린다
  _currentThemeQuery(list);   // 저장된 선택이 없으면 첫 테마를 켠다
  renderThemeChips(list);
  renderThemeRange();
  loadThemeProblems();
}

function renderThemeChips(list) {
  const st = _themeStateFor(themesPlatform);
  const box = document.getElementById('themes-chips');
  box.innerHTML = list.map(t => {
    const on = st.selected.has(t.id);
    return `<button type="button" class="theme-chip${on ? ' active' : ''}" aria-pressed="${on}" data-theme-id="${escapeHtml(t.id)}">${escapeHtml(t.label)}</button>`;
  }).join('');
  box.querySelectorAll('.theme-chip').forEach(btn => {
    btn.addEventListener('click', () => toggleTheme(btn));
  });
}

function toggleTheme(btn) {
  const st = _themeStateFor(themesPlatform);
  const id = btn.dataset.themeId;
  if (st.selected.has(id)) st.selected.delete(id); else st.selected.add(id);
  const on = st.selected.has(id);
  btn.classList.toggle('active', on);
  btn.setAttribute('aria-pressed', String(on));
  _saveThemeState();
  loadThemeProblems();
}

function renderThemeRange() {
  const st = _themeStateFor(themesPlatform);
  const options = platformSpec(themesPlatform).levelOptions()
    .map(([v, label]) => `<option value="${v}">${escapeHtml(label)}</option>`).join('');
  for (const [id, value] of [['themes-min', st.min], ['themes-max', st.max]]) {
    const select = document.getElementById(id);
    select.innerHTML = options;
    select.value = String(value);
    select.disabled = false;
  }
}

// 최소가 최대를 넘으면 반대쪽을 끌어 맞춘다 — 빈 범위(서버 400)를 만들지 않는다.
function changeThemeRange(which, value) {
  const st = _themeStateFor(themesPlatform);
  st[which] = value;
  if (st.min > st.max) {
    if (which === 'min') st.max = st.min; else st.min = st.max;
    document.getElementById('themes-min').value = String(st.min);
    document.getElementById('themes-max').value = String(st.max);
  }
  _saveThemeState();
  loadThemeProblems();
}

document.getElementById('themes-min').addEventListener('change', e => changeThemeRange('min', Number(e.target.value)));
document.getElementById('themes-max').addEventListener('change', e => changeThemeRange('max', Number(e.target.value)));

async function _fetchThemeProblems(query) {
  const params = new URLSearchParams({
    platform: query.platform, themes: query.themeIds.join(','), min: String(query.min), max: String(query.max),
  });
  return fetchJsonOk(`/api/themes/problems?${params}`, undefined, '문제 로딩 실패');
}

// localStorage 에는 플랫폼마다 마지막 쿼리 하나만 둔다 — 조합마다 키를 만들면 저장소가 끝없이 는다.
function _lsProblemsKey(platform) {
  return `themes:problems:v3:${platform}`;
}

function _cacheThemeProblems(query, data) {
  // 실패 응답(error 필드)은 캐시하지 않는다 — 다음 시도에서 다시 서버로.
  if (data.error) return;
  _themeProblemsCache.set(query.key, data);
  _lsSet(_lsProblemsKey(query.platform), { key: query.key, data });
}

function _cachedThemeProblems(query) {
  const mem = _themeProblemsCache.get(query.key);
  if (mem) return mem;
  const ls = _lsGet(_lsProblemsKey(query.platform), _LS_PROBLEMS_TTL_MS);
  if (ls && ls.key === query.key) {
    _themeProblemsCache.set(query.key, ls.data);
    return ls.data;
  }
  return null;
}

// 요청 세대 토큰 — 테마를 켠 직후 범위를 바꾸거나 플랫폼을 바꾸면 앞 요청의 늦은 응답이 뒤 화면을 덮는다
// (problem-modal.js 와 같은 규약). loadThemes·loadThemeProblems 가 함께 쓴다.
let _themeToken = 0;

async function loadThemeProblems({ force = false } = {}) {
  const result = document.getElementById('themes-result');
  const token = ++_themeToken;
  const query = _currentThemeQuery(_themeLists[themesPlatform] || []);
  if (query.themeIds.length === 0) {
    result.innerHTML = '<div class="alert alert-info">테마를 하나 이상 선택하세요.</div>';
    return;
  }

  if (!force) {
    const cached = _cachedThemeProblems(query);
    if (cached) { renderThemeProblems(result, cached); return; }
  }

  result.innerHTML = '<div class="alert alert-info"><span class="spinner"></span> 문제를 불러오는 중입니다...</div>';
  try {
    const data = await _fetchThemeProblems(query);
    // 캐시는 키가 있어 늦은 응답이어도 안전하다 — 렌더만 막는다.
    _cacheThemeProblems(query, data);
    if (token !== _themeToken) return;
    renderThemeProblems(result, data);
  } catch (e) {
    if (token !== _themeToken) return;
    showError(result, e.message);
  }
}

function renderThemeProblems(container, data) {
  const problems = data.problems || [];
  const themes = data.themes || [];
  const labelById = Object.fromEntries(themes.map(t => [t.id, t.label]));
  // 테마를 여러 개 켰을 때만 카드에 테마 이름을 붙인다 — 하나면 모두 같은 테마다.
  const showThemeTags = themes.length > 1;

  let html = '<div class="result-card">';
  html += `
    <div class="themes-list-header">
      <span class="rec-tag-title rec-tag-title-flush">${escapeHtml(themes.map(t => t.label).join(' · '))}</span>
      <button id="themes-refresh-btn" class="btn-toggle">새로고침</button>
    </div>`;

  if (data.error) {
    html += `<div class="alert alert-error">${escapeHtml(data.error)}</div>`;
  } else if (problems.length === 0) {
    html += '<div class="alert alert-info">이 범위에 표시할 문제가 없습니다. 이미 푼 문제는 제외됩니다.</div>';
  } else {
    // 응답은 난이도 오름차순이라 같은 그룹(티어 계열)이 이어 나온다.
    const spec = platformSpec(data.platform);
    const groups = [];
    for (const p of problems) {
      const name = spec.levelGroup(p);
      const last = groups[groups.length - 1];
      if (last && last.name === name) last.items.push(p); else groups.push({ name, items: [p] });
    }
    for (const group of groups) {
      html += `<h3 class="rec-tag-title">${escapeHtml(group.name)} · ${group.items.length}</h3>`;
      html += '<div class="rec-problems">';
      for (const p of group.items) {
        // CF 문제는 레이팅(*1300) 배지, 나머지는 tier·tier_name 배지 — 응답 항목의 필드로 갈린다.
        const badge = p.rating != null
          ? `<span class="tier-badge ${cfRatingClass(p.rating)}">*${escapeHtml(String(p.rating))}</span>`
          : tierBadgeHtml(difficultyClass(data.platform, p.tier), escapeHtml(p.tier_name));
        const tierLabel = p.rating != null ? `*${p.rating}` : p.tier_name;
        const label = escapeHtml(problemLabel({
          platform: data.platform, problem_id: p.problem_id, problem_ref: String(p.id),
        }));
        const tags = showThemeTags
          ? (p.themes || []).map(id =>
            `<span class="theme-tag">${escapeHtml(labelById[id] || id)}</span>`).join('')
          : '';
        html += `
          <div class="rec-problem-card is-clickable"
               data-platform="${escapeHtml(data.platform)}"
               data-ref="${escapeHtml(String(p.id))}"
               data-title="${escapeHtml(p.title)}"
               data-tier="${escapeHtml(String(tierLabel))}">
            <span>${label}. ${escapeHtml(p.title)}</span>
            <span class="rec-problem-meta">${tags}${badge}</span>
          </div>`;
      }
      html += '</div>';
    }
  }
  html += '</div>';
  container.innerHTML = html;

  document.getElementById('themes-refresh-btn')
    .addEventListener('click', () => loadThemeProblems({ force: true }));
  bindProblemClicks(container);
}

// 플랫폼 토글 — stats.js가 문서 전역 [data-platform]을 바인딩하므로 별도 속성(data-themes-platform)을 쓴다.
document.querySelectorAll('.btn-toggle[data-themes-platform]').forEach(btn => {
  btn.addEventListener('click', () => {
    if (btn.dataset.themesPlatform === themesPlatform) return;
    document.querySelectorAll('.btn-toggle[data-themes-platform]').forEach(b => {
      b.classList.remove('active');
      b.setAttribute('aria-pressed', 'false');
    });
    btn.classList.add('active');
    btn.setAttribute('aria-pressed', 'true');
    themesPlatform = btn.dataset.themesPlatform;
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
  const query = _currentThemeQuery(list);
  if (query.themeIds.length === 0 || _cachedThemeProblems(query)) return;
  _cacheThemeProblems(query, await _fetchThemeProblems(query));
}

window.addEventListener('load', () => {
  const idle = window.requestIdleCallback
    ? (cb) => requestIdleCallback(cb, { timeout: 5000 })
    : (cb) => setTimeout(cb, 2500);
  idle(() => { prefetchThemeData().catch(() => {}); });
});
