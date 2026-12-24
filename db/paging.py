"""목록 API 의 페이지네이션 공통 규약. 리뷰 기록·가져온 기록·문제 목록이 함께 쓴다."""

DEFAULT_PAGE_SIZE = 20
# 요청의 per_page 가 이보다 커도 이만큼만 준다.
_MAX_PAGE_SIZE = 100
# 화면이 고를 수 있는 페이지 크기(모두 _MAX_PAGE_SIZE 이하).
PAGE_SIZE_OPTIONS = (10, 20, 50)


def clamp_paging_bounds(page: int | None, per_page: int | None) -> tuple[int, int]:
    """(page, per_page) 를 안전한 범위로 자른다."""
    page = max(1, int(page or 1))
    per_page = min(_MAX_PAGE_SIZE, max(1, int(per_page or DEFAULT_PAGE_SIZE)))
    return page, per_page
