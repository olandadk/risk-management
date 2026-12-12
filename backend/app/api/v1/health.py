"""Health (04: /health/live = getLiveness, /health/ready = getReadiness). `security: []`."""

from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.api.dependencies import ReadinessServiceDep
from app.api.problem import ProblemError

router = APIRouter(prefix="/health", tags=["Health"])


class LivenessStatus(BaseModel):
    status: Literal["ok"]


@router.get("/live", operation_id="getLiveness", response_model=LivenessStatus)
async def get_liveness() -> LivenessStatus:
    return LivenessStatus(status="ok")


@router.get("/ready", operation_id="getReadiness", status_code=200, response_class=Response)
async def get_readiness(service: ReadinessServiceDep) -> Response:
    # 04 definerer hverken body for 200 eller 503; 503 følger den fælles fejlmodel (F1-02).
    if not await service.is_ready():
        raise ProblemError(503, detail="A required dependency is unavailable.")
    return Response(status_code=200)
