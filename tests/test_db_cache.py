"""db.cache 의 덮어쓰기와 만료 판정."""

import db


def test_cache_set_existing_key_overwrites_payload():
    db.cache_set("k", {"v": 1})
    db.cache_set("k", {"v": 2})
    assert db.cache_get_stale("k") == {"v": 2}


def test_cache_get_older_than_max_age_returns_none():
    db.cache_set("k", {"v": 1})
    # max_age_sec=0 이면 방금 쓴 값도 만료로 판정된다.
    assert db.cache_get("k", max_age_sec=0) is None
