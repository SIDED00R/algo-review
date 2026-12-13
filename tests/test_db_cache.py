"""db.cache 의 덮어쓰기와 만료 판정."""

import db


def test_set_cache_existing_key_overwrites_payload():
    db.set_cache("k", {"v": 1})
    db.set_cache("k", {"v": 2})
    assert db.get_stale_cache("k") == {"v": 2}


def test_get_cache_older_than_max_age_returns_none():
    db.set_cache("k", {"v": 1})
    # max_age_seconds=0 이면 방금 쓴 값도 만료로 판정된다.
    assert db.get_cache("k", max_age_seconds=0) is None
