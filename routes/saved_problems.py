from fastapi import APIRouter

import db
from routes.api_schemas import SavedProblemRequest
from routes.request_validation import require_platform, require_problem_reference

router = APIRouter()


@router.get("/api/saved-problems", response_model=None)
def list_saved_problems() -> dict[str, list[dict]]:
    return {"problems": db.get_saved_problems()}


@router.post("/api/saved-problems", response_model=None)
def save_problem_for_later(request: SavedProblemRequest) -> dict[str, bool]:
    reference = require_problem_reference(request.platform, request.problem_reference)
    db.save_problem_for_later(request.platform, reference, request.problem_id, request.title, request.tier_name)
    return {"ok": True}


@router.delete("/api/saved-problems/{platform}/{problem_reference}", response_model=None)
def delete_saved_problem(platform: str, problem_reference: str) -> dict[str, bool]:
    platform = require_platform(platform)
    db.delete_saved_problem(platform, require_problem_reference(platform, problem_reference))
    return {"ok": True}
