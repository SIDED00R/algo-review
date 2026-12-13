// 유효 기간이 있는 localStorage 저장. 테마 탭 캐시와 분할 손잡이 비율이 쓴다.

function readLocalStorage(key, ttlMilliseconds) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const {savedAt, data} = JSON.parse(raw);
    // savedAt 이 없으면 `Date.now() - undefined` 가 NaN 이고 `NaN > ttl` 은 false 라
    // 손상된 항목이 영원히 신선으로 판정된다.
    if (typeof savedAt !== 'number') return null;
    return Date.now() - savedAt > ttlMilliseconds ? null : data;
  } catch {
    return null;
  }
}

function writeLocalStorage(key, data) {
  try {
    localStorage.setItem(key, JSON.stringify({savedAt: Date.now(), data}));
  } catch {
    /* 프라이빗 모드/용량 초과 시 무시 — 메모리 캐시만으로 동작 */
  }
}
