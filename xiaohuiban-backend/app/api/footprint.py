"""学习足迹分析接口（会员核心权益）

免费用户：仅最近 7 天热力图 + 5 条时间线 + 基础统计，不返回时段分布与月度趋势。
会员用户：最长 365 天回溯 + 全部维度。
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.utils.auth import get_current_user
from app.services import footprint as fp

router = APIRouter(prefix="/api/footprint", tags=["学习足迹"])


class TrackRequest(BaseModel):
    action: str
    knowledge_point: str = ""
    detail: dict = {}


@router.get("/overview")
def overview(
    days: int = Query(365, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """足迹首屏全量数据"""
    return fp.build_overview(db, user, days)


@router.get("/heatmap")
def heatmap(
    days: int = Query(365, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学习热力图"""
    return fp.build_heatmap(db, user, days)


@router.get("/hourly")
def hourly(
    days: int = Query(365, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学习时段分布（会员）"""
    return fp.build_hourly(db, user, days)


@router.get("/timeline")
def timeline(
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """活跃时间线"""
    return fp.build_timeline(db, user, limit)


@router.get("/summary")
def summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """足迹统计总览"""
    return fp.build_summary(db, user)


@router.get("/trend")
def trend(
    months: int = Query(12, ge=1, le=36),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """月度活跃趋势（会员）"""
    return fp.build_monthly_trend(db, user, months)


@router.post("/track", status_code=201)
def track(
    req: TrackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """前端上报学习行为（查看资源、完成学习等）"""
    # 走查修复：校验行为类型白名单，避免任意伪造足迹数据
    if req.action not in fp.ACTION_LABELS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的行为类型: {req.action}，允许: {', '.join(fp.ACTION_LABELS)}",
        )
    fp.record_action(db, user.id, req.action, req.knowledge_point, req.detail)
    return {"message": "ok"}
