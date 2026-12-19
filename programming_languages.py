"""코드 리뷰 폼과 인앱 실행이 고를 수 있는 프로그래밍 언어 목록."""

# 코드 리뷰 폼의 제출 언어 — (값, 표시 이름, 에디터 모드). 값은 리뷰 기록에 저장되고 GitHub 파일 확장자
# (clients.file_extensions.get_file_extension)를 정한다. 에디터 모드는 CodeMirror 의 mode 이름이다.
REVIEW_LANGUAGES = (
    ("GNU C++17", "C++ (GNU C++17)", "text/x-c++src"),
    ("Python 3", "Python 3", "python"),
    ("PyPy3", "PyPy3", "python"),
    ("Java", "Java", "text/x-java"),
    ("Kotlin", "Kotlin", "text/x-kotlin"),
    ("C", "C", "text/x-csrc"),
    ("C#", "C#", "text/x-csharp"),
    ("Rust", "Rust", "rust"),
    ("Go", "Go", "go"),
    ("JavaScript", "JavaScript", "javascript"),
    ("TypeScript", "TypeScript", "application/typescript"),
    ("Swift", "Swift", "swift"),
    ("Ruby", "Ruby", "ruby"),
    ("MySQL", "MySQL (SQL)", "text/x-mysql"),
)
DEFAULT_REVIEW_LANGUAGE = "Python 3"

# 인앱 실행 언어(문제 풀기·코드 연습장) — (값, 표시 이름, 에디터 모드, 리뷰 언어 값, SQL 전용).
# 값은 실행기(algo-executor)와 LeetCode 채점이 받는 키다. SQL 은 LeetCode SQL 문제에서만 고를 수 있다.
RUN_LANGUAGES = (
    ("python3", "Python 3", "python", "Python 3", False),
    ("cpp", "C++ (GNU C++17)", "text/x-c++src", "GNU C++17", False),
    ("golang", "Go", "go", "Go", False),
    ("rust", "Rust", "rust", "Rust", False),
    ("mysql", "MySQL", "text/x-mysql", "MySQL", True),
)
