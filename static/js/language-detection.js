// 코드 본문에서 제출 언어를 추론한다. 반환값 도메인은 #code-language 의 option value 와
// 같고, 맞는 것이 없으면 '' 다. 순서가 규칙이다 — 좁은 마커가 먼저, 공유 마커가 나중.
const _LANGUAGE_PATTERNS = [
  // 1) 한 언어에만 나타나는 선언·호출 형태
  ['Kotlin', /\bfun\s+\w+\s*\(|\breadLine\(\)!!|\bval\s+\w+\s*=/],
  ['Rust', /\bfn\s+main\s*\(|\blet\s+mut\b|\buse\s+std::/],
  ['Go', /\bpackage\s+main\b|\bfmt\.(?:Print|Scan|Sprint|Fprint)/],
  ['C#', /\busing\s+System\b|\bConsole\s*\.\s*(?:Write|Read)/],
  [
    'Java',
    /\bpublic\s+class\b|\bSystem\s*\.\s*out\b|\bBufferedReader\b|\bScanner\b|\bimport\s+java\./,
  ],
  [
    'Swift',
    /\bimport\s+Foundation\b|\breadLine\(\)!(?!!)|\bfunc\s+\w+\s*\([^)]*\)\s*(?:->|\{)/,
  ],
  // 2) C 계열 — C++ 고유 마커가 있으면 C++, 없으면 C
  [
    'GNU C++17',
    /\bstd::|\bcout\b|\bcin\b|\busing\s+namespace\s+std\b|\bvector\s*<|\bendl\b/,
  ],
  ['C', /#include\b|\bprintf\s*\(|\bscanf\s*\(/],
  // 3) Ruby 는 C 뒤. `puts(…)`·`gets(…)` 는 C 표준 함수이기도 해 괄호 없는 관용형만 본다.
  [
    'Ruby',
    /\bputs\s+[^(\s]|\bgets\s*\.|\.to_i\b|\.to_s\b|^\s*(?:def|class|module)\s+\w[\s\S]*?^\s*end\s*$/m,
  ],
  // 4) TypeScript 는 JavaScript 의 상위집합이라 타입 표기로만 구분된다
  [
    'TypeScript',
    /\binterface\s+\w+\s*\{|:\s*(?:string|number|boolean|void|any)\b|\bas\s+(?:string|number)\b/,
  ],
  // 5) 여러 언어가 공유하는 마커
  ['JavaScript', /\bconsole\s*\.\s*log\b|\brequire\s*\(|\bdocument\s*\./],
  [
    'Python 3',
    /\bdef\s+\w+\s*\(|\bprint\s*\(|\binput\s*\(|\brange\s*\(|\bimport\s+\w/,
  ],
  // 6) SQL 은 마지막 — 다른 언어의 문자열 안에 든 SELECT 가 먼저 잡히지 않게. 대소문자를 패턴에
  //    적는다(테스트 파서가 플래그를 옮기지 않는다).
  ['MySQL', /\b(?:SELECT|select)\b[\s\S]*?\b(?:FROM|from)\b/],
];

function detectLanguage(code) {
  const source = code || '';
  for (const [language, pattern] of _LANGUAGE_PATTERNS) {
    if (pattern.test(source)) return language;
  }
  return '';
}
