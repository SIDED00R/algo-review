"""동시 쓰기 경합 — **Postgres 에서만 재현된다.**

SQLite 는 쓰기를 직렬화하므로 이 계열의 결함이 로컬 스위트에서는 절대 드러나지 않는다.
CI 의 postgres 다리(`.github/workflows/deploy.yml` 의 dialect 매트릭스)가 유일한 재현
환경이라, 이 파일은 그 다리에서만 돈다.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import IS_POSTGRES
from sqlalchemy import event, select
from sqlalchemy.orm import Session

import db
from db.connection import open_session
from db.tables import TagStatistic, WeaknessEmbedding
from definitions.review_efficiency import PENDING_EFFICIENCY

pytestmark = pytest.mark.skipif(
    not IS_POSTGRES, reason="SQLite 는 쓰기를 직렬화해 이 경합이 재현되지 않는다 (CI postgres 다리 전용)"
)


def _run_concurrently(call, count):
    """barrier 로 정렬해 동시에 출발시킨다. (결과, 예외) 목록을 돌려준다."""
    barrier = threading.Barrier(count)

    def run_worker(i):
        barrier.wait(timeout=60)
        return call(i)

    with ThreadPoolExecutor(max_workers=count) as executor:
        futures = [executor.submit(run_worker, i) for i in range(count)]
    errors = [future.exception() for future in futures if future.exception()]
    results = [future.result() for future in futures if not future.exception()]
    return results, errors


@pytest.fixture
def two_aligned_tag_inserts():
    """두 트랜잭션이 태그를 "없음" 으로 읽은 뒤 INSERT 를 함께 보내게 맞춘다."""
    gate = threading.Barrier(2)

    def wait_for_other_insert(session, _flush_context, _instances):
        if any(isinstance(row, TagStatistic) for row in session.new):
            gate.wait(timeout=30)

    event.listen(Session, "before_flush", wait_for_other_insert)
    yield
    event.remove(Session, "before_flush", wait_for_other_insert)


def _save_review_with_new_tag(problem_id):
    db.save_review(problem_id, "문제", 5, ["동시성_새태그"], "print(1)", "fb", "good", tier_name="Silver I")


@pytest.mark.usefixtures("two_aligned_tag_inserts")
def test_save_review_same_new_tag_from_two_transactions_saves_both():
    """둘 다 "없음" 을 본 뒤 INSERT 하면 뒤엣것이 PK 중복으로 진다.

    그 예외가 `save_review` 를 빠져나가면 이미 과금된 리뷰 행까지 롤백된다.
    """
    _, errors = _run_concurrently(_save_review_with_new_tag, 2)
    assert errors == []

    with open_session() as session:
        statistic = session.get(TagStatistic, "동시성_새태그")
    assert statistic.total_count == 2


def _claim_problem(_i):
    return db.claim_solved_problem("boj", "4000") is not None


def test_claim_solved_problem_concurrent_claims_only_one_succeeds():
    db.save_solved_problem(
        4000,
        "t",
        5,
        ["dp"],
        code="print(1)",
        language="Python 3",
        platform="boj",
        problem_reference="4000",
        tier_name="Silver I",
    )

    results, errors = _run_concurrently(_claim_problem, 4)
    assert errors == []
    assert sorted(results) == [False, False, False, True]


def test_update_pending_review_concurrent_fills_only_one_succeeds():
    """조회와 쓰기를 나누면 둘 다 "대기 상태" 를 보고 차례로 덮어써, 뒤늦게 도착한 리뷰가 앞선 것을 지운다."""
    db.save_review(
        problem_id=1,
        title="문제",
        tier=10,
        tags=["dp"],
        code="print(1)",
        feedback="",
        efficiency=PENDING_EFFICIENCY,
        problem_reference="1",
        language="Python 3",
    )
    target = db.get_reviews_by_problem("boj", "1")[0]["id"]

    def fill(_i):
        return db.update_pending_review(
            "boj",
            "1",
            {
                "efficiency": "good",
                "complexity": "",
                "better_algorithm": "",
                "feedback": "리뷰",
                "strengths": [],
                "weaknesses": [],
            },
            review_id=target,
        )

    results, errors = _run_concurrently(fill, 8)
    assert errors == []
    assert sorted(results) == [False, False, False, False, False, False, False, True]
    assert db.get_reviews_by_problem("boj", "1")[0]["efficiency"] == "good"


@pytest.mark.parametrize(
    ("meeting_point", "review_ids_by_worker", "expected_ids"),
    [
        # 각자 다른 회차를 넣어 잠근 뒤 만난다. 한 트랜잭션이면 서로의 회차를 기다려 교착이 된다.
        pytest.param("after_flush", [(1, 2), (2, 1)], [1, 2], id="opposite_order"),
        # 둘 다 회차 1이 없다고 본 뒤 넣는다. 진 쪽이 자기 나머지 회차까지 버리면 안 된다.
        pytest.param("before_flush", [(1, 2), (1, 3)], [1, 2, 3], id="same_first"),
    ],
)
def test_save_weakness_embeddings_overlapping_batches_saves_every_review(
    meeting_point, review_ids_by_worker, expected_ids
):
    """벡터가 밀렸을 때 두 회차를 함께 열면 배치가 겹친다. 교착이면 503, 유실이면 빈 목록이 된다."""
    gate, thread_state = threading.Barrier(2), threading.local()

    def wait_for_other_insert(*_):
        if not getattr(thread_state, "has_waited", False):
            thread_state.has_waited = True
            gate.wait(timeout=30)

    def save(i):
        embeddings = [(review_id, 0, [1.0] * 768) for review_id in review_ids_by_worker[i]]
        db.save_weakness_embeddings("model", embeddings)

    event.listen(Session, meeting_point, wait_for_other_insert)
    try:
        _, errors = _run_concurrently(save, 2)
    finally:
        event.remove(Session, meeting_point, wait_for_other_insert)
    assert errors == []

    with open_session() as session:
        assert sorted(session.scalars(select(WeaknessEmbedding.review_id))) == expected_ids
