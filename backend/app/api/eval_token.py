"""Mandatory public eval-token endpoint (rate-limited) + read-only eval report endpoint."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, get_settings
from app.db import get_db
from app.schemas import EvalTokenRequest, EvalTokenResponse
from app.security import eval_rate_limiter
from app.services.auth_service import create_eval_user_and_token

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse)
def issue_eval_token(
    payload: EvalTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    eval_rate_limiter.check(
        key=f"eval_token:{client_ip}",
        limit=settings.eval_token_rate_limit_per_minute,
        window_seconds=60,
    )
    _, token = create_eval_user_and_token(
        db,
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        budget=payload.budget,
    )
    return EvalTokenResponse(token=token)


@router.get("/report")
def get_eval_report():
    report_path = Path(PROJECT_ROOT) / "evals" / "report.json"
    if not report_path.exists():
        return {"exists": False, "note": "Run python evals/run_evals.py to generate evals/report.json."}
    data = json.loads(report_path.read_text(encoding="utf-8"))
    data["exists"] = True
    return data
