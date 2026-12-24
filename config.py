"""앱 전체의 환경변수 설정과 데이터베이스 접속 URL."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- 데이터베이스 ---
    # DATABASE_URL 을 직접 주면 최우선으로 사용한다(그 외 DB_* 는 무시).
    database_url: str | None = None

    db_type: str = "sqlite"  # "postgres" 면 PostgreSQL, 그 외는 SQLite
    db_socket: str | None = None  # Cloud SQL unix 소켓 경로(/cloudsql/<proj>:<region>:<inst>)
    db_name: str = "boj_review"
    db_user: str = "boj_user"
    db_password: str = ""
    db_host: str = "localhost"
    db_port: int = 5432
    db_path: str | None = None  # SQLite 파일 경로(미지정 시 리포 루트 coding_recommend.db)

    # --- OpenAI (또는 OpenAI 호환 엔드포인트) ---
    openai_api_key: str = ""
    # OpenAI 호환 엔드포인트를 제공하는 다른 제공자(예: Gemini)로 갈아끼울 때 지정한다.
    # 비워 두면 OpenAI 기본 엔드포인트를 쓴다 — 되돌리려면 이 값만 지우면 된다.
    openai_base_url: str | None = None
    # model 기본값은 번역이 gpt-4o-mini, 리뷰·리포트·질문·힌트가 gpt-4o 로 갈리고 max_tokens 기본값도 갈린다.
    # 그래서 None 으로 두고 llm/ 에서 폴백한다(env 로 설정하면 그 값을 함께 쓴다. 리포트의 토큰 상한만 따로다).
    openai_model: str | None = None
    openai_max_tokens: int | None = None
    openai_report_max_tokens: int = 1024
    openai_temperature: float = 0.3
    # 비슷한 지난 지적을 찾는 임베딩 모델. 비우면 찾지 않는다. 바꾸면 모든 지적을 다시 임베딩한다.
    openai_embedding_model: str = ""
    # 재시도는 타임아웃과 곱해져 실효 상한을 만든다 — 둘을 함께 조절할 수 있어야 한다.
    openai_max_retries: int = 1
    openai_timeout_seconds: int = 15

    # --- Claude 구독 (Claude Agent SDK) ---
    # `claude setup-token` 으로 발급한 장기 토큰. llm.claude_client 가 CLI 환경변수로 넘긴다.
    # 비어 있으면 모든 LLM 호출이 위의 OpenAI 호환 엔드포인트로 간다. 임베딩은 늘 그쪽으로 간다.
    claude_code_oauth_token: str = ""
    # CLI 모델 별칭(sonnet·opus 등). 비우면 구독 계정의 기본 모델.
    claude_model: str | None = None

    # --- Google 로그인 (운영 접근 제어, login_gate) ---
    # 셋 다 설정되면 허용 이메일로 로그인한 요청만 앱을 쓴다.
    google_client_id: str = ""
    google_client_secret: str = ""
    # 쉼표로 구분한 허용 구글 이메일.
    login_allowed_emails: str = ""

    # --- GitHub OAuth ---
    github_client_id: str = ""
    github_client_secret: str = ""
    # 서버 공개 URL — 구글 로그인·GitHub OAuth 콜백 주소와 쿠키 Secure 판정의 기준.
    application_url: str = "http://localhost:8080"

    # --- solved.ac (백준 문제 메타·문제 목록) ---
    # backstage.solved.ac 에 등록한 앱의 값. v4 API 는 모든 요청에 이 둘을 헤더로 요구한다.
    solved_ac_client_id: str = ""
    solved_ac_client_secret: str = ""

    # --- Codeforces ---
    codeforces_api_key: str | None = None
    codeforces_api_secret: str | None = None

    # --- LeetCode ---
    # 브라우저 로그인 쿠키(LEETCODE_SESSION). 내 제출 코드 가져오기와 뷰어의 예제 실행·제출(LeetCode 채점기)에 쓴다.
    # 공개 문제 조회에는 필요 없다. 채점기 호출은 csrftoken 쿠키도 필요하다.
    leetcode_session: str | None = None
    leetcode_csrf_token: str | None = None

    # --- 기타 ---
    cors_origins: str = "http://localhost:8080"
    # 격리된 실행 전용 서비스의 URL. 비어 있으면 /api/execute 는 403 이다.
    executor_url: str | None = None

    @property
    def sqlalchemy_url(self) -> URL | str:
        if self.database_url:
            return self.database_url

        if self.db_type.lower() == "postgres":
            if self.db_socket:
                # unix 소켓은 host 쿼리 파라미터로 넘긴다(psycopg2 가 소켓 디렉터리로 해석).
                return URL.create(
                    "postgresql+psycopg2",
                    username=self.db_user,
                    password=self.db_password,
                    database=self.db_name,
                    query={"host": self.db_socket},
                )
            return URL.create(
                "postgresql+psycopg2",
                username=self.db_user,
                password=self.db_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            )

        path = Path(self.db_path) if self.db_path else Path(__file__).parent / "coding_recommend.db"
        return f"sqlite:///{path.as_posix()}"


settings = Settings()
