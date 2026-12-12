"""build_readme 의 리뷰 섹션 규약 — 미지정 / 대기 / 완료 세 경우."""

import db
from routes.helpers import build_readme


def _readme(review=None):
    return build_readme("1000", "A+B", "Bronze V", ["구현"], "Python 3", "https://boj.kr/1000", review=review)


def test_readme_without_review_has_no_review_section():
    # 가져오기(import) 경로는 리뷰가 없다 — 섹션 자체가 나오지 않아야 한다.
    assert "## 코드 리뷰" not in _readme()


def test_readme_pending_review_shows_waiting_notice():
    out = _readme({"efficiency": db.PENDING_EFFICIENCY})
    assert "## 코드 리뷰" in out
    assert "AI 리뷰 대기 중" in out


def test_readme_uses_original_submitted_at_when_given():
    # 재업로드는 원래 제출 시각을 유지한다. tz 가 없는 값은 UTC 로 간주해 KST(+9)로 바꾼다.
    out = build_readme(
        "1000", "A+B", "Bronze V", ["구현"], "Python 3", "https://boj.kr/1000", submitted_at="2026-08-01T09:30:00"
    )
    assert "2026년 8월 1일 18:30:00" in out


def test_readme_converts_tz_aware_submitted_at_to_kst():
    out = build_readme(
        "1000", "A+B", "Bronze V", ["구현"], "Python 3", "https://boj.kr/1000", submitted_at="2026-08-01T09:30:00+00:00"
    )
    assert "2026년 8월 1일 18:30:00" in out


def test_readme_keeps_kst_submitted_at_unchanged():
    out = build_readme(
        "1000", "A+B", "Bronze V", ["구현"], "Python 3", "https://boj.kr/1000", submitted_at="2026-08-01T18:30:00+09:00"
    )
    assert "2026년 8월 1일 18:30:00" in out


def test_readme_completed_review_includes_details():
    out = _readme(
        {
            "efficiency": "good",
            "complexity": "O(N)",
            "space_complexity": "O(1)",
            "better_algorithm": "세그먼트 트리",
            "feedback": "잘 작성된 풀이입니다.",
            "strengths": ["가독성"],
            "weaknesses": ["엣지케이스"],
        }
    )
    assert "- 효율성: 효율적" in out
    assert "- 시간복잡도: O(N)" in out
    assert "- 공간복잡도: O(1)" in out
    assert "- 더 나은 알고리즘: 세그먼트 트리" in out
    assert "### 잘한 점" in out and "- 가독성" in out
    assert "### 개선할 점" in out and "- 엣지케이스" in out
    assert "### 상세 피드백" in out and "잘 작성된 풀이입니다." in out


def test_readme_review_text_escapes_single_tildes():
    # GitHub 는 `1~2, 3~4` 의 `2, 3` 을 취소선으로 그린다 — 리뷰가 쓰는 모든 칸에서 막는다.
    out = _readme(
        {
            "efficiency": "ok",
            "complexity": "O(N) ~ O(N log N)",
            "space_complexity": "O(1) ~ O(N)",
            "better_algorithm": "구간 1~2, 3~4 분할",
            "feedback": "범위 1~2, 3~4\n```python\nx = ~a\n```",
            "strengths": ["입력 1~2, 3~4 처리"],
            "weaknesses": ["반복 5~6, 7~8 회"],
        }
    )
    assert r"- 시간복잡도: O(N) \~ O(N log N)" in out
    assert r"- 공간복잡도: O(1) \~ O(N)" in out
    assert r"- 더 나은 알고리즘: 구간 1\~2, 3\~4 분할" in out
    assert r"- 입력 1\~2, 3\~4 처리" in out
    assert r"- 반복 5\~6, 7\~8 회" in out
    assert "범위 1\\~2, 3\\~4\n```python\nx = ~a\n```" in out
