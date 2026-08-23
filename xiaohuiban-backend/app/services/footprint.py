"""学习足迹分析服务

为「会员制解锁学习足迹分析」提供数据底座：
- 热力图（GitHub 风格活跃日历）
- 学习时段分布（24 小时桶）
- 活跃时间线（事件流）
- 连续打卡 / 最长连续 / 月度趋势 / 知识点 Top

免费用户仅可回溯最近 7 天且不返回时段分布与月度趋势；
会员用户可回溯最长 365 天并解锁全部维度。
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.learning_record import LearningRecord
from app.models.user import User
from app.services.membership import limits_of

# 存储层使用 naive UTC（datetime.utcnow），展示按东八区本地时间
LOCAL_TZ = timezone(timedelta(hours=8))

ACTION_LABELS = {
    "login": "登录打卡",
    "chat": "AI 对话",
    "view": "查看资源",
    "complete": "完成学习",
    "quiz": "完成测验",
    "resource": "生成资源",
    "path": "生成学习路径",
    "evaluation": "生成评估报告",
}


def to_local(dt: datetime | None) -> datetime | None:
    """把 naive UTC 时间转为东八区本地时间"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ)


def record_action(
    db: Session,
    user_id: int,
    action: str,
    knowledge_point: str = "",
    detail: dict | None = None,
    resource_id: int | None = None,
) -> LearningRecord:
    """写入一条学习行为（学习足迹的原子事件）"""
    rec = LearningRecord(
        user_id=user_id,
        action=action,
        resource_id=resource_id,
        knowledge_point=knowledge_point or "",
        detail=detail or {},
    )
    db.add(rec)
    db.commit()
    return rec


def _fetch_records(db: Session, user_id: int, days: int) -> list[LearningRecord]:
    start = datetime.utcnow() - timedelta(days=days)
    return (
        db.query(LearningRecord)
        .filter(LearningRecord.user_id == user_id, LearningRecord.created_at >= start)
        .order_by(LearningRecord.created_at.asc())
        .all()
    )


def _effective_days(user: User, requested: int) -> tuple[int, bool]:
    """按会员等级收敛可回溯天数，返回 (实际天数, 是否被限制)"""
    limits = limits_of(user)
    max_days = limits["footprint_days"]
    days = max(1, min(requested, max_days))
    return days, days < requested


def build_heatmap(db: Session, user: User, days: int = 365) -> dict:
    """学习热力图 + 活跃日历"""
    days, limited = _effective_days(user, days)
    records = _fetch_records(db, user.id, days)

    counter: Counter[str] = Counter()
    action_counter: Counter[str] = Counter()
    for r in records:
        local = to_local(r.created_at)
        if not local:
            continue
        key = local.strftime("%Y-%m-%d")
        counter[key] += 1
        action_counter[r.action] += 1

    today = to_local(datetime.utcnow()).date()
    start_date = today - timedelta(days=days - 1)

    # 按周对齐（周一为每周第一天），便于前端按列渲染
    grid_start = start_date - timedelta(days=start_date.weekday())
    cells = []
    cur = grid_start
    while cur <= today:
        key = cur.strftime("%Y-%m-%d")
        count = counter.get(key, 0)
        level = 0 if count == 0 else min(4, 1 + count // 2)
        cells.append({"date": key, "count": count, "level": level})
        cur += timedelta(days=1)

    max_count = max(counter.values()) if counter else 0
    return {
        "days": days,
        "range_start": start_date.strftime("%Y-%m-%d"),
        "range_end": today.strftime("%Y-%m-%d"),
        "cells": cells,
        "max_count": max_count,
        "action_breakdown": dict(action_counter),
        "limited": limited,
    }


def build_hourly(db: Session, user: User, days: int = 365) -> dict:
    """学习时段分布（24 小时）"""
    if not limits_of(user)["footprint_hourly"]:
        return {"unlocked": False, "hours": [], "peak_hour": None}

    days, _ = _effective_days(user, days)
    records = _fetch_records(db, user.id, days)
    buckets = [0] * 24
    for r in records:
        local = to_local(r.created_at)
        if local:
            buckets[local.hour] += 1
    peak = buckets.index(max(buckets)) if max(buckets) else None
    return {"unlocked": True, "hours": buckets, "peak_hour": peak, "days": days}


def build_timeline(db: Session, user: User, limit: int = 50) -> dict:
    """活跃时间线（最近 N 条学习事件）"""
    cap = limits_of(user)["footprint_timeline"]
    limit = max(1, min(limit, cap))
    records = (
        db.query(LearningRecord)
        .filter(LearningRecord.user_id == user.id)
        .order_by(LearningRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    items = []
    for r in records:
        local = to_local(r.created_at)
        detail = r.detail or {}
        items.append({
            "id": r.id,
            "action": r.action,
            "action_label": ACTION_LABELS.get(r.action, r.action),
            "knowledge_point": r.knowledge_point,
            "detail": detail,
            "time": local.strftime("%Y-%m-%d %H:%M") if local else None,
            "date": local.strftime("%Y-%m-%d") if local else None,
        })
    return {"items": items, "limit": limit, "cap": cap}


def compute_streak(db: Session, user_id: int, lookback_days: int = 400) -> int:
    """当前连续打卡天数（从今天或昨天向前回推，登录奖励/足迹总览共用）

    独立函数的原因：打卡奖励在登录时触发，此时不应依赖完整 build_summary 的开销。
    """
    records = (
        db.query(LearningRecord.created_at)
        .filter(LearningRecord.user_id == user_id, LearningRecord.created_at >= datetime.utcnow() - timedelta(days=lookback_days))
        .all()
    )
    day_set = {to_local(created_at).strftime("%Y-%m-%d") for (created_at,) in records if to_local(created_at)}
    today = to_local(datetime.utcnow()).date()
    streak = 0
    cursor = today
    if today.strftime("%Y-%m-%d") not in day_set:
        cursor = today - timedelta(days=1)
    while cursor.strftime("%Y-%m-%d") in day_set:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def build_summary(db: Session, user: User) -> dict:
    """足迹总览：活跃强度、连续打卡、知识点分布"""
    limits = limits_of(user)
    days, _ = _effective_days(user, limits["footprint_days"])
    records = _fetch_records(db, user.id, days)

    day_set = set()
    points: Counter[str] = Counter()
    hour_counter: Counter[int] = Counter()
    for r in records:
        local = to_local(r.created_at)
        if not local:
            continue
        day_set.add(local.strftime("%Y-%m-%d"))
        if r.knowledge_point:
            points[r.knowledge_point] += 1
        hour_counter[local.hour] += 1

    today = to_local(datetime.utcnow()).date()
    # 连续打卡：复用独立函数（day_set 已按有效窗口取好，此处内联同逻辑）
    streak = 0
    cursor = today
    if today.strftime("%Y-%m-%d") not in day_set:
        cursor = today - timedelta(days=1)
    while cursor.strftime("%Y-%m-%d") in day_set:
        streak += 1
        cursor -= timedelta(days=1)

    sorted_days = sorted(day_set)
    max_streak = 0
    run = 0
    prev = None
    for d in sorted_days:
        cur = datetime.strptime(d, "%Y-%m-%d").date()
        if prev and (cur - prev).days == 1:
            run += 1
        else:
            run = 1
        max_streak = max(max_streak, run)
        prev = cur

    week_start = today - timedelta(days=today.weekday())
    this_week = sum(
        1 for d in day_set
        if week_start <= datetime.strptime(d, "%Y-%m-%d").date() <= today
    )

    return {
        "total_actions": len(records),
        "active_days": len(day_set),
        "current_streak": streak,
        "max_streak": max_streak,
        "this_week_days": this_week,
        "window_days": days,
        "avg_daily": round(len(records) / days, 2) if days else 0,
        "top_knowledge_points": [
            {"name": k, "count": v} for k, v in points.most_common(8)
        ],
        "peak_hour": hour_counter.most_common(1)[0][0] if hour_counter else None,
    }


def build_monthly_trend(db: Session, user: User, months: int = 12) -> dict:
    """月度活跃趋势"""
    if not limits_of(user)["footprint_monthly_trend"]:
        return {"unlocked": False, "items": []}

    start = datetime.utcnow() - timedelta(days=30 * months)
    records = (
        db.query(LearningRecord)
        .filter(LearningRecord.user_id == user.id, LearningRecord.created_at >= start)
        .all()
    )
    buckets: defaultdict[str, int] = defaultdict(int)
    for r in records:
        local = to_local(r.created_at)
        if local:
            buckets[local.strftime("%Y-%m")] += 1

    items = []
    cur = to_local(start).date().replace(day=1)
    now = to_local(datetime.utcnow()).date().replace(day=1)
    while cur <= now:
        key = cur.strftime("%Y-%m")
        items.append({"month": key, "count": buckets.get(key, 0)})
        # 下个月
        cur = (cur.replace(day=28) + timedelta(days=7)).replace(day=1)

    return {"unlocked": True, "items": items}


def build_overview(db: Session, user: User, days: int = 365) -> dict:
    """一次性返回足迹全量数据（前端首屏）"""
    heatmap = build_heatmap(db, user, days)
    return {
        "heatmap": heatmap,
        "hourly": build_hourly(db, user, heatmap["days"]),
        "timeline": build_timeline(db, user),
        "summary": build_summary(db, user),
        "monthly_trend": build_monthly_trend(db, user),
        "is_member": limits_of(user)["footprint_days"] > 7,
    }
