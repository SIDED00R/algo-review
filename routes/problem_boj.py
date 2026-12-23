"""백준 문제 뷰어 — 문제 페이지의 본문·제한·예제를 CF 뷰어와 같은 모양으로 돌려준다.

한국어 본문은 원문 그대로 두고, 외국어 본문은 섹션마다 한국어로 번역한다. `statement_sections_html` 은 화면이
정화해 그리는 HTML 이고, `statement_sections_ko` 는 같은 섹션의 텍스트판이다(질문 칸 문맥·GitHub README 본문).
`translation_failed` 는 외국어 본문을 다 번역하지 못해 원문이 섞여 있다는 표시다. 예제는 번역하지 않으며
이 앱의 실행기(stdin/stdout)로 채점한다.
"""

import asyncio

from fastapi import APIRouter, HTTPException

import clients as api_client
from clients.boj_problem import convert_section_html_to_text
from llm.statement_translator import has_prose, is_foreign_statement
from routes.problem_cache import viewer_cache
from routes.request_validation import require_problem_reference
from routes.statement_translation import translate_or_keep_original
from routes.upstream_failures import build_upstream_failure

router = APIRouter()


@router.get("/api/problem/boj/{problem_id}", response_model=None)
async def get_boj_problem(problem_id: str) -> dict:
    number = int(require_problem_reference("boj", problem_id))
    cache_key = f"boj:{number}"
    return await viewer_cache.run_deduplicated(cache_key, lambda: _scrape_and_translate(cache_key, number))


async def _scrape_and_translate(cache_key: str, problem_id: int) -> dict:
    raw = await _scrape(problem_id)
    sections_html, sections_text = raw["sections_html"], raw["sections_text"]
    translation_ok = True
    if is_foreign_statement(sections_html.values()):
        sections_html, translation_ok = await _translate_sections(sections_html, raw["title"])
        sections_text = {key: convert_section_html_to_text(html) for key, html in sections_html.items()}

    result = {
        "problem_id": raw["problem_id"],
        "title": raw["title"],
        "time_limit": raw["time_limit"],
        "memory_limit": raw["memory_limit"],
        "statement_sections_html": sections_html,
        "statement_sections_ko": sections_text,
        "translation_failed": not translation_ok,
        "samples": raw["samples"],
        "url": raw["url"],
    }
    await viewer_cache.save_result(cache_key, result, translation_ok)
    return result


async def _scrape(problem_id: int) -> dict:
    try:
        # 동기 HTTP 호출(최대 10초)이라 이벤트 루프를 막지 않게 스레드로 뺀다.
        return await asyncio.to_thread(api_client.scrape_boj_problem, problem_id)
    except api_client.ProblemNotFoundError as e:
        # 없는 문제다 — 502 는 절대 성공하지 않을 재시도를 유도한다.
        raise HTTPException(status_code=404, detail=str(e)) from None
    except Exception as e:
        raise build_upstream_failure("백준 문제 페이지 로딩 실패", e) from e


async def _translate_sections(sections_html: dict[str, str], title: str) -> tuple[dict[str, str], bool]:
    """(섹션별 본문, 전부 번역됐는지). 수식이나 숫자뿐인 섹션은 번역기에 보내지 않는다."""
    keys = [key for key, html in sections_html.items() if has_prose(html)]
    results = await asyncio.gather(
        *(
            translate_or_keep_original(sections_html[key], title, source="Baekjoon Online Judge", html=True, latex=True)
            for key in keys
        )
    )
    translated = sections_html | {key: html for key, (html, _) in zip(keys, results, strict=True)}
    # 번역기가 원문을 그대로 돌려줄 수 있다 — 결과가 여전히 외국어면 실패로 보고 다시 시도하게 한다.
    return translated, all(ok for _, ok in results) and not is_foreign_statement(translated.values())
