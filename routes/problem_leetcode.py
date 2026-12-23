"""LeetCode 문제 뷰어 — 본문 HTML 을 받아 한국어로 번역해 돌려준다.

예제 실행·제출은 LeetCode 채점기가 한다(`routes/leetcode_judge.py`). 응답의 `samples` 는 공식 예제의
입력만 담고(`{"input": ...}`), 기대 출력은 채점기가 계산해 준다. `judge: "leetcode"` 가 프런트에
그 경로를 알린다. `code_snippets` 는 뷰어 언어별 공식 코드 스텁이고,
`statement_text_ko` 는 번역 본문의 텍스트판(GitHub README 용)이다.
"""

import asyncio

from fastapi import APIRouter, HTTPException

import clients as api_client
from clients.leetcode import convert_leetcode_html_to_text, normalize_leetcode_problem_reference
from clients.leetcode_judge import JUDGE_LANGUAGES, split_example_cases
from routes.problem_cache import viewer_cache
from routes.statement_translation import translate_or_keep_original
from routes.upstream_failures import build_upstream_failure

router = APIRouter()


@router.get("/api/problem/leetcode/{problem_reference}", response_model=None)
async def get_leetcode_problem(problem_reference: str) -> dict:
    try:
        slug = normalize_leetcode_problem_reference(problem_reference)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    cache_key = f"leetcode:{slug}"
    return await viewer_cache.run_deduplicated(cache_key, lambda: _fetch_and_translate(cache_key, slug))


async def _fetch_and_translate(cache_key: str, slug: str) -> dict:
    raw = await _fetch(slug)
    content_ko, translated = await translate_or_keep_original(
        raw["content_html"], raw["title"], source="LeetCode", html=True
    )

    result = {
        "title": raw["title"],
        "problem_id": raw["problem_id"],
        "difficulty": raw["difficulty"],
        "tier": raw["tier"],
        "category": raw["category"],
        "is_paid_only": raw["is_paid_only"],
        "tags": raw["tags"],
        "content_html_ko": content_ko,
        # GitHub push 의 README 본문. 프런트가 push 요청의 description 으로 보낸다 — 없으면 서버가
        # 영문 원문을 새로 긁어 넣는다(CF 의 statement_sections_ko 와 같은 역할).
        "statement_text_ko": convert_leetcode_html_to_text(content_ko) if content_ko else "",
        "url": raw["url"],
        "translated": translated,
        "judge": "leetcode",
        "samples": [
            {"input": case} for case in split_example_cases(raw.get("example_testcases", ""), raw.get("metadata", ""))
        ],
        # 에디터 초기 코드. 임시 저장본이 없을 때만 프런트가 채운다. 뷰어 언어 select 값 = 채점 언어라
        # 그 밖의 스텁은 싣지 않는다.
        "code_snippets": {
            language: code for language, code in (raw.get("code_snippets") or {}).items() if language in JUDGE_LANGUAGES
        },
    }
    await viewer_cache.save_result(cache_key, result, translated)
    return result


async def _fetch(slug: str) -> dict:
    try:
        # 동기 HTTP 호출이라 이벤트 루프를 막지 않게 스레드로 뺀다.
        return await asyncio.to_thread(api_client.scrape_leetcode_problem, slug)
    except api_client.ProblemNotFoundError as e:
        # 형식은 맞지만 없는 문제다 — 502 는 절대 성공하지 않을 재시도를 유도한다.
        raise HTTPException(status_code=404, detail=str(e)) from None
    except api_client.UpstreamUnavailableError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        raise build_upstream_failure("LeetCode 문제 로딩 실패", e) from e
