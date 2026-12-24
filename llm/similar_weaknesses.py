"""리뷰의 '개선할 점'과 뜻이 비슷한 지난 지적을 찾는다. 문장을 임베딩해 벡터 거리로 가르고, 가독성 지적은 뺀다."""

import logging

from openai import OpenAIError

import db
from config import settings
from db.tables import EMBEDDING_DIMENSIONS
from definitions.weakness_types import is_mistake
from llm.llm_client import get_client

logger = logging.getLogger("uvicorn.error")

# gemini-embedding-2 는 용도를 글 앞에 적는다. 문구가 다른 벡터끼리는 비교할 수 없어, 바꾸면 weakness_embeddings 를 비운다.
_TASK_PREFIX = "task: sentence similarity | query: "
# 이 거리 아래면 같은 지적으로 본다. gemini-embedding-2 에 맞춘 값이라 모델이나 _TASK_PREFIX 를 바꾸면 다시 정한다.
_MAX_DISTANCE = 0.10
# 한 요청에 임베딩할 문장 수. Gemini 무료 등급은 문장 하나를 요청 1건으로 세고 분당 100건, 하루 1,000건을 받는다(실측).
_BATCH_SIZE = 25
_SHOWN_PROBLEM_COUNT = 3


def _embed_missing_weaknesses(first_review_id: int | None = None) -> int:
    """벡터가 없는 회차를 최근 것부터 한 요청 분량만 임베딩하고 그 문장 수를 돌려준다.

    first_review_id 회차가 남아 있으면 그것부터 한다. 한 회차의 문장은 나누지 않는다.
    """
    model = settings.openai_embedding_model
    reviews = db.get_reviews_without_embeddings(model)
    reviews.sort(key=lambda review: review["id"] != first_review_id)
    batch: list[tuple[int, int, str]] = []
    for review in reviews:
        points = [(review["id"], i, text) for i, text in enumerate(review["weaknesses"]) if is_mistake(text)]
        if batch and len(batch) + len(points) > _BATCH_SIZE:
            break
        batch += points
    if not batch:
        return 0

    response = get_client().embeddings.create(
        model=model,
        input=[_TASK_PREFIX + text for _, _, text in batch],
        dimensions=EMBEDDING_DIMENSIONS,
        encoding_format="float",
    )
    if len(response.data) != len(batch):
        raise ValueError(f"임베딩 {len(batch)}개를 요청했는데 {len(response.data)}개가 왔습니다.")
    db.save_weakness_embeddings(
        model,
        [
            (review_id, position, item.embedding)
            for (review_id, position, _), item in zip(batch, response.data, strict=True)
        ],
    )
    return len(batch)


def find_similar_weaknesses(review_id: int) -> list[dict]:
    """그 회차의 지적 가운데 지난 문제에서도 받은 것을 [{weakness, problem_count, items}] 로 돌려준다.

    items 는 문제마다 가장 가까운 지적 하나씩, 가까운 것부터 _SHOWN_PROBLEM_COUNT 개다.
    임베딩하지 못하면 이미 저장된 벡터만으로 찾는다. 임베딩 모델을 정하지 않았으면 빈 목록이다.
    """
    model = settings.openai_embedding_model
    if not model:
        return []
    try:
        _embed_missing_weaknesses(review_id)
    except (OpenAIError, ValueError) as e:
        logger.warning("약점 임베딩 실패, 저장된 것만으로 찾는다: %s: %s", type(e).__name__, e)

    groups: dict[str, dict[tuple[str, str], dict]] = {}
    for match in db.find_similar_weaknesses(review_id, model, _MAX_DISTANCE):
        problems = groups.setdefault(match.pop("weakness"), {})
        problems.setdefault((match["platform"], match["problem_reference"]), match)
    return [
        {"weakness": weakness, "problem_count": len(problems), "items": list(problems.values())[:_SHOWN_PROBLEM_COUNT]}
        for weakness, problems in groups.items()
    ]
