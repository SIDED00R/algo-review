"""SQLAlchemy 2.0 ORM 모델 — 운영 스키마와 컬럼·기본값·인덱스명이 일치한다.

주의:
- 날짜 컬럼(created_at/imported_at/updated_at)은 Text 로 유지한다. 기존 데이터가 ISO 문자열이고
  ISO 는 사전순=시간순이라 정렬이 유효하다. DateTime 으로 바꾸면 기존 행 파싱이 깨진다.
- tags/strengths/weaknesses 는 Text + json 문자열로 유지한다(운영 컬럼이 TEXT).
- 인덱스명은 기존과 정확히 일치시켜야 향후 autogenerate 가 drop/create 노이즈를 내지 않는다.
- 속성 이름과 DB 컬럼 이름이 다른 것(problem_reference ← problem_ref, target_repository ← target_repo)은
  컬럼 이름을 명시한다. 운영 스키마의 컬럼 이름은 그대로다.
"""

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Index, Integer, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIMENSIONS = 768


class Base(DeclarativeBase):
    pass


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(Integer, nullable=False)
    platform: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'boj'"))
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, nullable=False, server_default=text("''"))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False)
    tier_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    tags: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    feedback: Mapped[str] = mapped_column(Text, nullable=False)
    efficiency: Mapped[str] = mapped_column(Text, nullable=False)
    complexity: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    space_complexity: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    better_algorithm: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    strengths: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    weaknesses: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    # 불러오기로 폼을 복원할 때 쓴다. 사용자가 붙여 넣은 원문만 담는다 —
    # 서버가 스크래핑한 본문은 재제출 시 어차피 다시 해석된다(routes/problem_resolve.py).
    problem_statement: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    # 문제 뷰어에서 잰 풀이 시간(초). 재지 않은 회차는 0 이다.
    solve_seconds: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # 가져온 기록을 리뷰한 회차만 원래 사이트에서 푼 시각이 있다. created_at 은 리뷰한 시각이다.
    solved_at: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        Index("idx_reviews_platform", "platform"),
        Index("idx_reviews_platform_ref", "platform", "problem_ref"),
        Index("idx_reviews_created_at", "created_at"),
        # get_review_history 의 `WHERE platform=? ORDER BY created_at DESC LIMIT 20` 용.
        # 없으면 platform 인덱스로 고른 행을 전부 임시 B-트리에 넣어 정렬한다.
        Index("idx_reviews_platform_created", "platform", "created_at"),
    )


class WeaknessEmbedding(Base):
    __tablename__ = "weakness_embeddings"

    # reviews.weaknesses 배열의 position 번째 문장(0부터)이다. 문장은 reviews 에만 둔다.
    review_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    position: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    # 모델이 다르면 벡터를 비교할 수 없다.
    model: Mapped[str] = mapped_column(Text, nullable=False)
    # SQLite 에는 '[0.1,0.2,…]' 글자로 들어간다.
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS), nullable=False)


class TagStatistic(Base):
    __tablename__ = "tag_stats"

    tag: Mapped[str] = mapped_column(Text, primary_key=True)
    good_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    poor_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class SolvedHistory(Base):
    __tablename__ = "solved_history"

    problem_id: Mapped[int] = mapped_column(Integer, nullable=False)
    platform: Mapped[str] = mapped_column(Text, primary_key=True, server_default=text("'boj'"))
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True, server_default=text("''"))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False)
    tier_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    tags: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    code: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    imported_at: Mapped[str] = mapped_column(Text, nullable=False)
    # 원래 사이트에서 푼 시각. GitHub 저장소에서 가져온 백준 기록에는 없어 빈 문자열이다.
    solved_at: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))

    __table_args__ = (
        Index("idx_solved_platform_ref", "platform", "problem_ref"),
        Index("idx_solved_imported_at", "imported_at"),
    )


class GithubSetting(Base):
    __tablename__ = "github_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    access_token: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    github_username: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    target_repository: Mapped[str] = mapped_column("target_repo", Text, nullable=False, server_default=text("''"))


class ApiCache(Base):
    __tablename__ = "api_cache"

    cache_key: Mapped[str] = mapped_column(Text, primary_key=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class CodeDraft(Base):
    __tablename__ = "code_drafts"

    # 키 하나가 에디터 자리 하나다 — 문제 뷰어는 '{platform}:{ref}', 언어별 풀이 모드는 '{platform}:{ref}:{language}',
    # 코드 리뷰 탭은 'review'.
    draft_key: Mapped[str] = mapped_column(Text, primary_key=True)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    # 복원할 때 되돌릴 언어 선택 값이다.
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    # 임시 저장 목록에 보일 문제 제목과 난이도 이름이다. 뷰어가 저장할 때 함께 보낸다.
    title: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    tier_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    # 코드 리뷰 탭 저장본만 쓴다 — 고른 플랫폼과 입력칸의 문제 번호 '{platform}:{입력값}'.
    problem_input: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # 만든 시점의 약한 분야 [{"tag", "search_tag"}] JSON.
    weak_tags: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (Index("idx_reports_platform_created", "platform", "created_at"),)


class SavedProblem(Base):
    __tablename__ = "saved_problems"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True)
    # 화면에 보일 번호다. LeetCode 는 problem_ref 가 slug 라 따로 둔다.
    problem_id: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    tier_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class RecommendationFeedback(Base):
    __tablename__ = "recommendation_feedback"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True)
    # recommender.FEEDBACKS 의 키.
    feedback: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class ProblemMark(Base):
    __tablename__ = "problem_marks"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    is_favorite: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # 제출 없이 '복습함'을 누른 시각 목록 JSON.
    repeated_at: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))


class ProblemHint(Base):
    __tablename__ = "problem_hints"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True)
    # 1 부터 센다(problem_tutor.HINT_STEPS).
    step: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class ImportSource(Base):
    __tablename__ = "import_sources"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    # Codeforces 핸들, LeetCode 사용자 이름, BaekjoonHub 저장소(owner/repo). 키·토큰은 담지 않는다.
    account: Mapped[str] = mapped_column(Text, nullable=False)
    import_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    attempted_at: Mapped[str] = mapped_column(Text, nullable=False)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class LanguageSolution(Base):
    __tablename__ = "language_solutions"

    # 리뷰한 문제를 다른 언어로 다시 푼 풀이다. 문제·언어마다 최신 하나만 둔다.
    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True)
    # 인앱 실행 언어 값(programming_languages.RUN_LANGUAGES 각 항목의 첫 값)이다.
    language: Mapped[str] = mapped_column(Text, primary_key=True)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class Problem(Base):
    __tablename__ = "problems"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    problem_reference: Mapped[str] = mapped_column("problem_ref", Text, primary_key=True)
    # 백준과 LeetCode 의 문제 번호. Codeforces 는 번호가 따로 없어 0 이다.
    problem_id: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # 백준 티어, Codeforces 레이팅, LeetCode 난이도(1~3). 0 은 난이도 없음이다.
    level: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # 화면에 보일 태그 이름과, 조건으로 거를 때 쓰는 태그 키의 JSON 배열.
    tags: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    tag_keys: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'[]'"))
    solved_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    __table_args__ = (
        Index("idx_problems_platform_level", "platform", "level"),
        Index("idx_problems_platform_id", "platform", "problem_id"),
    )


class ProblemCatalog(Base):
    __tablename__ = "problem_catalogs"

    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    # 이 시각이 지나면 문제 목록을 다시 확인한다(problem_catalog.update_due_catalogs).
    next_check_at: Mapped[str] = mapped_column(Text, nullable=False)
