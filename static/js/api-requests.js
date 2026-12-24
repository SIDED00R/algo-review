// 서버 API 호출 골격 — JSON 응답 읽기와 목록 조회 쿼리스트링.

/** 응답 JSON 을 읽는다. 실패 상태면 서버의 detail, 없으면 fallbackMessage 로 던진다. */
async function fetchJsonOk(url, options, fallbackMessage) {
  const response = await fetch(url, options);
  const text = await response.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch (e) {
    // JSON 이 아닌 응답(프록시 오류 페이지 등) — 본문 앞머리를 함께 보여준다.
    throw new Error(
      `응답 형식 오류(${response.status}): ${text.slice(0, 100)}`,
      {cause: e}
    );
  }
  // 422 의 detail 은 객체 배열이라 getErrorDetail 로 편다.
  if (!response.ok) throw new Error(getErrorDetail(data) || fallbackMessage);
  return data;
}

/** body 를 JSON 본문으로 POST 한다. */
function postJson(url, body, fallbackMessage) {
  return fetchJsonOk(
    url,
    {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body),
    },
    fallbackMessage
  );
}

/** `/api/…/{platform}/{problem_reference}` 꼴의 문제 하나짜리 주소. */
function buildProblemUrl(prefix, platform, reference) {
  return `${prefix}/${encodeURIComponent(platform)}/${encodeURIComponent(reference)}`;
}

/** 번호나 주소로 문제 하나의 식별자·제목·난이도를 찾는다. */
function lookupProblem(platform, reference) {
  return fetchJsonOk(
    `/api/problem/lookup?${new URLSearchParams({platform, reference})}`,
    undefined,
    '문제를 찾지 못했습니다.'
  );
}

function getErrorDetail(data) {
  const detail = data && data.detail;
  if (Array.isArray(detail)) {
    return detail
      .map(item => (item && item.msg) || '')
      .filter(Boolean)
      .join(' / ');
  }
  return typeof detail === 'string' ? detail : '';
}

/** 객체를 쿼리스트링으로. 빈 값은 뺀다(서버 기본값 사용). */
function buildListQuery(parameters) {
  const searchParameters = new URLSearchParams();
  Object.entries(parameters).forEach(([key, value]) => {
    if (value !== '' && value !== null && value !== undefined) {
      searchParameters.set(key, String(value));
    }
  });
  return searchParameters.toString();
}

/** 난이도 그룹 키를 tier 범위로 푼다. 경계는 서버 표(APPLICATION_METADATA)의 백준 그룹이다.
 *  백준 티어 체계라 platform 도 boj 로 고정하므로, 쿼리 객체의 맨 뒤에 펴서 앞의 platform 을 덮는다. */
function getTierGroupParameters(key) {
  const group = getTierFilterGroups().find(tierGroup => tierGroup.key === key);
  if (!group) return {};
  return {tier_min: group.low, tier_max: group.high, platform: 'boj'};
}
