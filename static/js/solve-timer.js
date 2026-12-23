// 문제 뷰어의 풀이 시간 — 문제를 열면 재기 시작하고, 닫았다 다시 열면 이어서 잰다. 리뷰로 넘어갈 때 함께 보낸다.
const SOLVE_TIMES_KEY = 'viewer:solve-times:v1';
const SOLVE_TIMES_LIMIT = 100;
// 한 번에 더하는 상한(초). 뒤에 둔 탭은 1분에 한 번만 깨우고, 절전에서 깨어나면 잔 시간이 한꺼번에 온다.
const MAX_TICK_SECONDS = 120;

const solveTimer = document.getElementById('pm-timer');
const solveTimerValue = document.getElementById('pm-timer-value');
const solveTimerToggle = document.getElementById('pm-timer-toggle');

// 재고 있는 문제의 `platform:reference`. 뷰어가 닫혔거나 시간을 재지 않는 모드면 null 이다.
let timedProblemKey = null;
let solveSeconds = 0;
// 마지막으로 더한 시각(밀리초). 멈춰 있으면 null 이다.
let lastTickMilliseconds = null;

/** 저장된 시간들 [[`platform:reference`, 초], …]. 최근에 잰 문제가 뒤에 있다. */
function readSolveTimes() {
  return readLocalStorage(SOLVE_TIMES_KEY) || [];
}

function writeSolveTime(key, seconds) {
  const others = readSolveTimes().filter(([savedKey]) => savedKey !== key);
  // 열었다 바로 닫은 문제가 자리를 차지하지 않게 1초부터 남긴다.
  const times = seconds >= 1 ? [...others, [key, seconds]] : others;
  writeLocalStorage(SOLVE_TIMES_KEY, times.slice(-SOLVE_TIMES_LIMIT));
}

function renderSolveTimer() {
  const minutes = String(Math.floor(solveSeconds / 60)).padStart(2, '0');
  const seconds = String(Math.floor(solveSeconds % 60)).padStart(2, '0');
  solveTimerValue.textContent = `${minutes}:${seconds}`;
  solveTimerToggle.textContent =
    lastTickMilliseconds === null ? '계속' : '일시정지';
}

/** 마지막으로 더한 뒤 흐른 시간을 더하고 저장한다. */
function addElapsedTime() {
  if (timedProblemKey === null || lastTickMilliseconds === null) return;
  const now = Date.now();
  const elapsedSeconds = (now - lastTickMilliseconds) / 1000;
  solveSeconds += Math.min(Math.max(elapsedSeconds, 0), MAX_TICK_SECONDS);
  lastTickMilliseconds = now;
  writeSolveTime(timedProblemKey, solveSeconds);
  renderSolveTimer();
}

/** 뷰어가 문제를 열 때 부른다. isTimed 가 아니면(언어별 풀이 모드) 타이머를 숨기고 재지 않는다. */
function startSolveTimer(platform, reference, isTimed) {
  stopSolveTimer();
  solveTimer.classList.toggle('hidden', !isTimed);
  if (!isTimed) return;
  timedProblemKey = `${platform}:${reference}`;
  solveSeconds =
    readSolveTimes().find(([key]) => key === timedProblemKey)?.[1] ?? 0;
  lastTickMilliseconds = Date.now();
  renderSolveTimer();
}

function stopSolveTimer() {
  addElapsedTime();
  timedProblemKey = null;
  lastTickMilliseconds = null;
}

/** 지금 잰 풀이 시간(초). 재지 않으면 0 이다. */
function readSolveSeconds() {
  addElapsedTime();
  return timedProblemKey === null ? 0 : Math.round(solveSeconds);
}

/** 리뷰로 기록한 문제의 시간을 지운다. 다시 풀면 0 부터 잰다. */
function clearSolveTime(platform, reference) {
  writeSolveTime(`${platform}:${reference}`, 0);
}

solveTimerToggle.addEventListener('click', () => {
  addElapsedTime();
  lastTickMilliseconds = lastTickMilliseconds === null ? Date.now() : null;
  renderSolveTimer();
});
document.getElementById('pm-timer-reset').addEventListener('click', () => {
  if (!confirm('이 문제의 풀이 시간을 0 으로 되돌릴까요?')) return;
  solveSeconds = 0;
  if (lastTickMilliseconds !== null) lastTickMilliseconds = Date.now();
  writeSolveTime(timedProblemKey, 0);
  renderSolveTimer();
});
setInterval(addElapsedTime, 1000);
