import asyncio

import requests
from fastapi import APIRouter, HTTPException

import clients as api_client
from clients.codeforces import normalize_codeforces_problem_reference
from routes.problem_cache import viewer_cache
from routes.statement_translation import translate_or_keep_original
from routes.upstream_failures import build_upstream_failure

router = APIRouter()


@router.get("/api/problem/codeforces/{problem_reference}", response_model=None)
async def get_codeforces_problem(problem_reference: str) -> dict:
    # 정규화한 형태를 캐시 키로 쓴다 — `4A`·`4/A`·`4-A` 는 같은 문제인데 대문자화만
    # 하면 항목이 셋으로 갈리고, 404 메시지도 입력에 따라 흔들린다.
    try:
        reference_key = "".join(str(part) for part in normalize_codeforces_problem_reference(problem_reference))
    except ValueError:
        raise HTTPException(status_code=400, detail="잘못된 문제 번호 형식 (예: 4A, 1234B)") from None
    cache_key = f"codeforces:{reference_key}"
    return await viewer_cache.run_deduplicated(
        cache_key, lambda: _scrape_and_translate(cache_key, reference_key, problem_reference)
    )


async def _scrape_and_translate(cache_key: str, reference_key: str, problem_reference: str) -> dict:
    raw = await _scrape(reference_key, problem_reference)
    title = raw["title"]
    (
        (statement_ko, statement_ok),
        (input_ko, input_ok),
        (output_ko, output_ok),
        (note_ko, note_ok),
    ) = await asyncio.gather(
        translate_or_keep_original(raw["statement"], title, source="Codeforces"),
        translate_or_keep_original(raw["input"], title, source="Codeforces"),
        translate_or_keep_original(raw["output"], title, source="Codeforces"),
        translate_or_keep_original(raw["note"], title, source="Codeforces"),
    )

    result = {
        "title": title,
        "time_limit": raw["time_limit"],
        "memory_limit": raw["memory_limit"],
        "statement_sections_ko": {
            "statement": statement_ko,
            "input": input_ko,
            "output": output_ko,
            "note": note_ko,
        },
        "samples": raw["samples"],
        "url": raw["url"],
        "contest_id": raw["contest_id"],
        "index": raw["index"],
    }
    # 본문이 없는 200 페이지(구조 변경, 점검)를 오래 저장하면 그 문제는 계속 빈 화면이다.
    all_ok = bool(statement_ko) and statement_ok and input_ok and output_ok and note_ok
    await viewer_cache.save_result(cache_key, result, all_ok)
    return result


async def _scrape(reference_key: str, problem_reference: str) -> dict:
    try:
        # 동기 HTTP 호출(최대 10초)이라 이벤트 루프를 막지 않게 스레드로 뺀다.
        return await asyncio.to_thread(api_client.scrape_codeforces_problem, problem_reference)
    except ValueError as e:
        raise HTTPException(400, "잘못된 문제 번호 형식 (예: 4A, 1234B)") from e
    except requests.HTTPError as e:
        # 형식은 맞지만 없는 문제다 — 502 는 절대 성공하지 않을 재시도를 유도한다.
        if e.response is not None and e.response.status_code == 404:
            raise HTTPException(404, f"Codeforces 에 없는 문제입니다: {reference_key}") from None
        raise build_upstream_failure("CF 페이지 로딩 실패", e) from e
    except Exception as e:
        raise build_upstream_failure("CF 페이지 로딩 실패", e) from e
