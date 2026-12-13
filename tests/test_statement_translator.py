"""문제 본문 번역 — 수식 이미지 마커는 번호로 바꿔 보내고 번역문에서 원래 URL 로 되돌린다."""

import claude_client
import statement_translator

_URL_A = "https://espresso.codeforces.com/a7487d7e62f90136b78ae3fbf0a008396f146e13.png"
_URL_B = "https://espresso.codeforces.com/488158367221f441ba94b9475c03436069df2a7e.png"


def test_translate_statement_reordered_markers_restore_their_own_urls(monkeypatch):
    # 번역문은 어순이 바뀌어 마커 순서도 바뀐다. 번호마다 제 URL 로 돌아가야 다른 수식 이미지가 끼지 않는다.
    monkeypatch.setattr(claude_client.settings, "claude_code_oauth_token", "tok")
    monkeypatch.setattr(claude_client, "complete", lambda system, user: "상대는 ⟦img:1⟧ 이고 확률은 ⟦img:0⟧ 이다")

    translated = statement_translator.translate_statement(
        f"probability is ⟦img:{_URL_A}⟧ and the rival is ⟦img:{_URL_B}⟧", "t", source="Codeforces"
    )

    assert translated == f"상대는 ⟦img:{_URL_B}⟧ 이고 확률은 ⟦img:{_URL_A}⟧ 이다"
