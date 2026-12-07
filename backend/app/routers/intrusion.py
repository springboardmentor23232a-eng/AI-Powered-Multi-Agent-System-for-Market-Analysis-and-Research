from fastapi import APIRouter, Depends, HTTPException, Query

from ..dependencies import (
    CurrentUser,
    require_permissions,
    require_resource_access,
    get_db,
)
from ..services import intrusion_ml, intrusion_service

router = APIRouter(prefix="/intrusion", tags=["intrusion prediction"])
VIEW = require_permissions("network.view")
BEHAVIOR = require_resource_access("network.behavior", "network.view")


@router.get("/status")
def intrusion_status(user: CurrentUser = Depends(VIEW)):
    return intrusion_service.get_model_status()


@router.get("/model/metrics")
def intrusion_model_metrics(user: CurrentUser = Depends(BEHAVIOR)):
    try:
        metrics = intrusion_service.get_model_metrics()
    except intrusion_ml.ModelNotReadyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if metrics is None:
        raise HTTPException(
            status_code=503,
            detail="No evaluated CICIDS2017 baseline is available.",
        )
    return metrics


def _predictions(conn, limit):
    try:
        return intrusion_service.get_scored_flows(conn, limit=limit)
    except intrusion_ml.ModelNotReadyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc


@router.get("/threats")
def threat_predictions(
    limit: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(BEHAVIOR),
    conn=Depends(get_db),
):
    return _predictions(conn, limit)


@router.get("/probabilities")
def attack_probabilities(
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(BEHAVIOR),
    conn=Depends(get_db),
):
    return _predictions(conn, limit)


@router.get("/risk-scores")
def risk_scores(
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(BEHAVIOR),
    conn=Depends(get_db),
):
    return _predictions(conn, limit)


@router.get("/forecast")
def intrusion_forecast(
    user: CurrentUser = Depends(BEHAVIOR),
    conn=Depends(get_db),
):
    try:
        return intrusion_service.get_intrusion_forecast(conn)
    except intrusion_ml.ModelNotReadyError as exc:
        return {
            "available": False,
            "reason": "model_not_trained",
            "message": str(exc),
            "history": [],
            "forecast": [],
        }
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
