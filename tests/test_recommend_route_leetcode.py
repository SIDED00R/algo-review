"""LeetCode 추천 난이도 밴드 — (same_min, same_max, hard_min, hard_max)."""

import recommender


def test_build_bands_leetcode_easy_average_searches_same_level_and_one_level_up_to_hard():
    assert recommender.build_bands("leetcode", 1.2) == (1, 1, 2, 3)


def test_build_bands_leetcode_half_average_rounds_up_to_hard():
    # 프런트 배지 Math.round(2.5)=3 과 같아야 배지와 범위가 맞는다(round() 는 2 다).
    assert recommender.build_bands("leetcode", 2.5) == (3, 3, 3, 3)


def test_build_bands_leetcode_boj_scale_average_clamps_to_hard():
    assert recommender.build_bands("leetcode", 10.0) == (3, 3, 3, 3)
