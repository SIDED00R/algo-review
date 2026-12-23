"""리뷰 효율 판정의 값과 표시 이름."""

# 리뷰 응답의 판정(llm.code_review) — 화면(application_metadata)과 GitHub README(services.solution_readme)가 같이 쓴다.
EFFICIENCY_LABELS = {"good": "효율적", "ok": "보통", "poor": "비효율적"}
# "리뷰 없이 GitHub에 올리기"로 저장된 행(모델이 준 판정 good/ok/poor 와 구분).
PENDING_EFFICIENCY = "pending"
# 리뷰가 고르는 판정과 리뷰 없이 등록한 행 — (키, 이름).
EFFICIENCIES = (*EFFICIENCY_LABELS.items(), (PENDING_EFFICIENCY, "리뷰 대기"))
