/** 저장된 시각 문자열을 Date 로. 오프셋이 없으면 UTC 로 본다
 *  (서버 `timestamps.parse_stored` 와 같은 규칙). JS 는 오프셋 없는 ISO 를 로컬 시각으로 읽는다. */
function parseStoredTime(value) {
  const text = String(value || '').trim();
  if (!text) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(text);
  const date = new Date(hasZone ? text : `${text}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** 보는 사람의 시간대 기준 `YYYY-MM-DD`. 저장값은 UTC 라 문자열을 자르면 안 된다. */
function formatLocalDate(value) {
  const date = parseStoredTime(value);
  if (!date) return '';
  const padTwoDigits = number => String(number).padStart(2, '0');
  return `${date.getFullYear()}-${padTwoDigits(date.getMonth() + 1)}-${padTwoDigits(date.getDate())}`;
}

/** 보는 사람의 시간대 기준 `MM-DD HH:MM`. */
function formatLocalMonthDayTime(value) {
  const date = parseStoredTime(value);
  if (!date) return '';
  const padTwoDigits = number => String(number).padStart(2, '0');
  const monthDay = `${padTwoDigits(date.getMonth() + 1)}-${padTwoDigits(date.getDate())}`;
  return `${monthDay} ${padTwoDigits(date.getHours())}:${padTwoDigits(date.getMinutes())}`;
}
