"""reports 테이블 CRUD — 만들 때마다 한 행씩 쌓이는 종합 리포트."""

import json

from sqlalchemy import delete, select

from db.connection import open_session
from db.tables import Report
from timestamps import get_utc_now_iso


def _serialize_report(report: Report) -> dict:
    return {
        "id": report.id,
        "platform": report.platform,
        "content": report.content,
        "weak_tags": json.loads(report.weak_tags),
        "created_at": report.created_at,
    }


def save_report(platform: str, content: str, weak_tags: list[dict]) -> dict:
    """종합 리포트를 저장하고 저장한 내용을 돌려준다.

    weak_tags 는 만든 시점의 약한 분야 [{"tag": 표시 이름, "search_tag": 추천 검색 키}] 다.
    """
    report = Report(
        platform=platform,
        content=content,
        weak_tags=json.dumps(weak_tags, ensure_ascii=False),
        created_at=get_utc_now_iso(),
    )
    with open_session(commit=True) as session:
        session.add(report)
        session.flush()
        return _serialize_report(report)


def get_reports(platform: str, limit: int) -> list[dict]:
    """최근 것부터 limit 개."""
    with open_session() as session:
        reports = session.scalars(
            select(Report).where(Report.platform == platform).order_by(Report.created_at.desc()).limit(limit)
        ).all()
        return [_serialize_report(report) for report in reports]


def delete_report(report_id: int) -> bool:
    """리포트 하나를 지운다. 지웠으면 True, 그 id 가 없으면 False."""
    with open_session(commit=True) as session:
        return session.execute(delete(Report).where(Report.id == report_id)).rowcount > 0
