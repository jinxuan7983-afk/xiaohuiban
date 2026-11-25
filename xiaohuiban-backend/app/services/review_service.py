"""遗忘曲线复习服务 — 艾宾浩斯间隔重复 + SM-2 算法

纯算法模块：不依赖 LLM，保证可单测、可离线运行。

SM-2 核心规则（quality 为复习自评 0-5）：
- quality >= 3 视为"记得"：repetitions+1，间隔按 1天 → 3天 → 6天 → 上次间隔×ease 递增
- quality < 3 视为"遗忘"：repetitions 归零，间隔重置为 1 天，lapse_count+1
- ease_factor 随评分调整：EF' = EF + (0.1 - (5-q)×(0.08 + (5-q)×0.02))，下限 1.3
- 连续通过 >= 5 次且间隔 >= 30 天 → 标记 mastered（不再进入到期提醒）

记忆保持率（艾宾浩斯遗忘曲线 R = e^(-t/S)）：
- t = 距上次复习的天数，S = 记忆强度（用当前 interval_days 近似）
- 刚复习完 R≈100%，随时间指数衰减，复习把 S 拉高从而使曲线"变平"
"""
import math
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.review import ReviewSchedule

# SM-2 通过后的前三级间隔（天），之后按 上次间隔 × ease_factor 增长
SM2_BASE_INTERVALS = [1, 3, 6]
# 判定掌握的阈值
MASTERY_REPETITIONS = 5
MASTERY_INTERVAL_DAYS = 30
# ease_factor 下限
MIN_EASE = 1.3


def next_ease(ease: float, quality: int) -> float:
    """SM-2 难度系数更新"""
    q = max(0, min(5, quality))
    new_ease = ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    return round(max(MIN_EASE, new_ease), 3)


def next_interval(repetitions: int, interval_days: float, ease: float) -> float:
    """通过 repetitions 次复习后的下一间隔（天）

    0次→1天（首次学习后），1次→3天，2次→6天，3次及以上→上次间隔×ease
    """
    if repetitions <= 0:
        return float(SM2_BASE_INTERVALS[0])
    if repetitions <= len(SM2_BASE_INTERVALS) - 1:
        return float(SM2_BASE_INTERVALS[repetitions])
    return round(interval_days * ease, 2)


def retention(schedule: ReviewSchedule, now: datetime | None = None) -> float:
    """记忆保持率估算 R = e^(-t/S)，返回 0~1

    - 从未复习过：从创建时间起算
    - S 取当前 interval_days（记忆强度），t 为距上次学习/复习的天数
    """
    now = now or datetime.utcnow()
    base = schedule.last_reviewed_at or schedule.created_at or now
    t_days = max(0.0, (now - base).total_seconds() / 86400)
    s_days = max(0.5, float(schedule.interval_days or 1.0))
    return round(math.exp(-t_days / s_days), 4)


def schedule_for_knowledge(
    db: Session, user_id: int, knowledge_point: str,
    source: str = "chat", memory_item_id: int | None = None,
) -> ReviewSchedule:
    """学习事件发生时创建/刷新复习计划

    - 已有计划：不改复习进度，仅在"从未复习过"时把 next_review_at 前移到 1 天后
      （同一知识点当天反复学到不重置进度）
    - 无计划：创建，首次复习在 1 天后（艾宾浩斯第一个记忆节点）
    """
    kp = (knowledge_point or "").strip()
    if not kp:
        raise ValueError("knowledge_point 不能为空")

    sch = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.user_id == user_id, ReviewSchedule.knowledge_point == kp)
        .first()
    )
    if sch:
        if memory_item_id:
            sch.memory_item_id = memory_item_id
        if sch.review_count == 0:
            # 学过但还没复习过 → 到期时间前移到本次学习后 1 天
            sch.next_review_at = datetime.utcnow() + timedelta(days=SM2_BASE_INTERVALS[0])
        db.commit()
        return sch

    sch = ReviewSchedule(
        user_id=user_id,
        knowledge_point=kp,
        memory_item_id=memory_item_id,
        source=source,
        repetitions=0,
        ease_factor=2.5,
        interval_days=SM2_BASE_INTERVALS[0],
        next_review_at=datetime.utcnow() + timedelta(days=SM2_BASE_INTERVALS[0]),
        status="learning",
    )
    db.add(sch)
    db.commit()
    return sch


def get_due_reviews(db: Session, user_id: int, now: datetime | None = None) -> list[ReviewSchedule]:
    """到期未复习的计划（next_review_at <= now，不含已掌握）"""
    now = now or datetime.utcnow()
    return (
        db.query(ReviewSchedule)
        .filter(
            ReviewSchedule.user_id == user_id,
            ReviewSchedule.status != "mastered",
            ReviewSchedule.next_review_at <= now,
        )
        .order_by(ReviewSchedule.next_review_at.asc())
        .all()
    )


def apply_review_result(
    db: Session, schedule: ReviewSchedule, quality: int, now: datetime | None = None,
) -> ReviewSchedule:
    """提交复习自评（0-5），按 SM-2 更新计划

    返回更新后的 schedule（调用方可读 next_review_at / status）。
    """
    now = now or datetime.utcnow()
    quality = max(0, min(5, int(quality)))
    schedule.review_count += 1

    if quality >= 3:
        schedule.repetitions += 1
        schedule.ease_factor = next_ease(schedule.ease_factor, quality)
        schedule.interval_days = next_interval(schedule.repetitions, schedule.interval_days, schedule.ease_factor)
        if schedule.repetitions >= MASTERY_REPETITIONS and schedule.interval_days >= MASTERY_INTERVAL_DAYS:
            schedule.status = "mastered"
    else:
        schedule.repetitions = 0
        schedule.lapse_count += 1
        # 遗忘：间隔重置为 1 天，ease 惩罚性下调
        schedule.ease_factor = next_ease(schedule.ease_factor, quality)
        schedule.interval_days = float(SM2_BASE_INTERVALS[0])
        schedule.status = "learning"

    schedule.last_reviewed_at = now
    schedule.next_review_at = now + timedelta(days=schedule.interval_days)
    db.commit()
    return schedule


def days_overdue(schedule: ReviewSchedule, now: datetime | None = None) -> int:
    """逾期天数（未到期为 0）"""
    now = now or datetime.utcnow()
    delta = (now - schedule.next_review_at).total_seconds() / 86400
    return max(0, int(delta))


def serialize_schedule(schedule: ReviewSchedule, now: datetime | None = None) -> dict:
    """API 序列化（含保持率/逾期天数）"""
    return {
        "id": schedule.id,
        "knowledge_point": schedule.knowledge_point,
        "repetitions": schedule.repetitions,
        "ease_factor": schedule.ease_factor,
        "interval_days": schedule.interval_days,
        "next_review_at": schedule.next_review_at.isoformat() if schedule.next_review_at else None,
        "last_reviewed_at": schedule.last_reviewed_at.isoformat() if schedule.last_reviewed_at else None,
        "review_count": schedule.review_count,
        "lapse_count": schedule.lapse_count,
        "status": schedule.status,
        "source": schedule.source,
        "retention": retention(schedule, now),
        "days_overdue": days_overdue(schedule, now),
        "has_hints": bool(schedule.hints),
    }
