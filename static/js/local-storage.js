// 이 브라우저에만 남기는 값. 분할 손잡이 비율, 풀이 시간, 난이도를 물을 추천 문제가 쓴다.
// 값을 {data} 로 감싼다 — 예전 버전이 남긴 {savedAt, data} 도 그대로 읽힌다.

/** 저장한 값. 없거나 읽을 수 없으면 null 이다. */
function readLocalStorage(key) {
  try {
    return JSON.parse(localStorage.getItem(key))?.data ?? null;
  } catch {
    // 저장소가 막혔거나 값이 깨졌으면 없는 것으로 본다.
    return null;
  }
}

function writeLocalStorage(key, data) {
  try {
    localStorage.setItem(key, JSON.stringify({data}));
  } catch {
    /* 저장이 막혔거나 용량이 찼으면 이번 화면에서만 쓴다 */
  }
}
