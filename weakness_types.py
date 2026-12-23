"""리뷰의 '개선할 점' 문장을 유형으로 묶어 반복되는 약점을 센다. AI 를 부르지 않고 낱말로만 가른다."""

import re

# (키, 이름, 낱말 패턴). 앞에서부터 처음 맞는 유형 하나로 센다 — 'O(N²) 라 변수명도…' 처럼 여럿에 걸치는
# 문장이 많아 좁은 유형을 앞에, 낱말이 흔한 유형을 뒤에 둔다.
_WEAKNESS_TYPES = (
    ("correctness", "정확성", r"반례|오답|틀린 답|틀린 결과|잘못된 (답|결과)|정답이 아닌|정확하지 않"),
    ("edge_case", "경계 조건", r"엣지|경계|예외 (처리|상황)|빈 (입력|배열|문자열)|범위 (검사|초과|밖)|오버플로"),
    ("memory", "메모리와 재귀", r"메모리|공간 ?복잡도|재귀|스택 ?오버"),
    ("input_output", "입출력", r"입출력|입력 (속도|처리|받)|출력 (속도|처리)|sys\.stdin|버퍼|flush|endl"),
    (
        "data_structure",
        "자료구조 선택",
        r"자료 ?구조|deque|popleft|pop\(0\)|heapq|힙|해시|딕셔너리|우선순위 ?큐|\bset\b",
    ),
    (
        "time_complexity",
        "시간 복잡도",
        r"시간 ?복잡도|O\(|비효율|느리|느려|시간 ?초과|최적화|(중복|반복|불필요한) ?(계산|연산|순회|탐색|정렬)|메모이제이션",
    ),
    (
        "readability",
        "가독성",
        r"가독성|변수 ?(명|이름)|함수 ?(명|이름|분리|로 분리)|이름|주석|간결|하드코딩|매직|중복 코드|중복된 코드|구조화|들여쓰기",
    ),
)
_COMPILED_TYPES = tuple((key, label, re.compile(pattern, re.I)) for key, label, pattern in _WEAKNESS_TYPES)
_OTHER_TYPE = ("other", "기타")

# '별다른 단점을 찾을 수 없음'처럼 약점이 없다고 적은 문장은 세지 않는다.
_NO_WEAKNESS_RE = re.compile(
    r"(단점|부족한 점|문제점|개선할 점|개선점|약점|아쉬운 점)[^.]*(없|찾기 어렵|보이지 않|발견되지 않)"
)


def _is_weakness(text: object) -> bool:
    return isinstance(text, str) and bool(text.strip()) and not _NO_WEAKNESS_RE.search(text)


def _classify(text: str) -> tuple[str, str]:
    return next(((key, label) for key, label, pattern in _COMPILED_TYPES if pattern.search(text)), _OTHER_TYPE)


def is_mistake(text: object) -> bool:
    """풀이의 실수를 적은 문장인지. 가독성 지적은 거의 모든 회차에 있어 뺀다.

    기준(위 낱말 패턴)을 바꾸면 weakness_embeddings 를 비워야 이미 임베딩한 회차에도 반영된다.
    """
    return _is_weakness(text) and _classify(text)[0] != "readability"


def group_weaknesses(reviews: list[dict]) -> list[dict]:
    """db.get_weaknesses 의 회차들을 유형별 [{key, label, problem_count, items}] 로 묶는다.

    같은 문제를 여러 번 내면 같은 지적이 되풀이되므로 문장이 아니라 문제 수로 세고 문제 수가 많은 유형부터 준다.
    어느 유형에도 안 맞는 문장은 '기타'로 맨 뒤에 둔다. items 는 받은 순서(최근 회차부터)다.
    """
    groups: dict[tuple[str, str], list[dict]] = {}
    for review in reviews:
        problem = {key: value for key, value in review.items() if key != "weaknesses"}
        for text in review["weaknesses"]:
            if _is_weakness(text):
                groups.setdefault(_classify(text), []).append({**problem, "text": text.strip()})
    result = [
        {
            "key": key,
            "label": label,
            "problem_count": len({item["problem_reference"] for item in items}),
            "items": items,
        }
        for (key, label), items in groups.items()
    ]
    return sorted(result, key=lambda group: (group["key"] == _OTHER_TYPE[0], -group["problem_count"]))
