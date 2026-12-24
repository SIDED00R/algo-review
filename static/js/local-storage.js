// 이 브라우저에만 남기는 값. 분할 손잡이 비율, 풀이 시간, 난이도를 물을 추천 문제가 쓴다.
// 값을 {data} 로 감싼다 — 예전 버전이 남긴 {savedAt, data} 도 그대로 읽힌다.

function readLocalStorage(key) {
  try {
    return JSON.parse(localStorage.getItem(key))?.data ?? null;
  } catch {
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
