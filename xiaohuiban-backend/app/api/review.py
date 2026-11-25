"""复习中心接口 — 遗忘曲线复习计划 + 渐进式披露提示"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.models.review import ReviewSchedule
from app.models.memory import MemoryItem
from app.utils.auth import get_current_user
from app.services import review_service, memory_service
from app.services.course_knowledge import KP_BY_NAME, COURSE_NAME

router = APIRouter(prefix="/api/review", tags=["复习中心"])


@router.get("/due")
def get_due_reviews(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """今日到期复习清单（含保持率/逾期天数）"""
    due = review_service.get_due_reviews(db, user.id)
    return {
        "count": len(due),
        "items": [review_service.serialize_schedule(s) for s in due],
    }


@router.get("/schedule")
def get_schedule(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """全部复习计划时间线（含已掌握）"""
    schedules = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.user_id == user.id)
        .order_by(ReviewSchedule.next_review_at.asc())
        .all()
    )
    return [review_service.serialize_schedule(s) for s in schedules]


class ScheduleCreateRequest(BaseModel):
    knowledge_point: str


@router.post("/schedule")
def create_schedule(
    req: ScheduleCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """把知识点纳入遗忘曲线复习计划（幂等：已有计划不重置复习进度）"""
    if req.knowledge_point not in KP_BY_NAME:
        raise HTTPException(status_code=404, detail="知识点不存在")
    schedule = review_service.schedule_for_knowledge(
        db, user.id, req.knowledge_point, source="manual"
    )
    return review_service.serialize_schedule(schedule)


@router.get("/stats")
def get_stats(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """复习统计：今日待复习/已掌握/学习中/平均保持率 + 未来 7 天到期分布

    curve_locked：免费版不返回"复习后预期"对比曲线所需数据（会员权益）。
    """
    from app.services.membership import is_member, FREE_LIMITS, MEMBER_LIMITS

    schedules = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.user_id == user.id)
        .all()
    )
    now = datetime.utcnow()
    due = [s for s in schedules if s.status != "mastered" and s.next_review_at <= now]
    mastered = [s for s in schedules if s.status == "mastered"]
    learning = [s for s in schedules if s.status != "mastered"]

    # 未来 7 天到期分布
    due_by_day = []
    for offset in range(7):
        day = (now + timedelta(days=offset)).date()
        if offset == 0:
            count = len(due)
        else:
            count = sum(
                1 for s in learning
                if s.next_review_at and s.next_review_at.date() == day
            )
        due_by_day.append({
            "date": day.isoformat(),
            "label": day.strftime("%m-%d"),
            "count": count,
        })

    avg_retention = None
    if learning:
        avg_retention = round(
            sum(review_service.retention(s, now) for s in learning) / len(learning), 4,
        )

    is_mem = is_member(user)
    return {
        "course": COURSE_NAME,
        "total": len(schedules),
        "due_today": len(due),
        "mastered": len(mastered),
        "learning": len(learning),
        "avg_retention": avg_retention,
        "due_by_day": due_by_day,
        "due_items": [review_service.serialize_schedule(s) for s in due[:10]],
        # 免费版只展示单条遗忘曲线，不展示"复习后预期"对比与完整提醒清单
        "curve_locked": not is_mem,
        "review_reminder_limit": MEMBER_LIMITS["review_reminder_limit"] if is_mem else FREE_LIMITS["review_reminder_limit"],
    }


class ReviewResultRequest(BaseModel):
    quality: int  # 0-5 自评：5 完全记得 / 4-3 想起来了 / 0-2 忘了


@router.post("/{schedule_id}/result")
def submit_review_result(
    schedule_id: int,
    req: ReviewResultRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """提交复习自评 → SM-2 算法更新复习计划，返回下次复习时间"""
    schedule = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.id == schedule_id, ReviewSchedule.user_id == user.id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="复习计划不存在")

    if not 0 <= req.quality <= 5:
        raise HTTPException(status_code=422, detail="quality 取值 0-5")

    review_service.apply_review_result(db, schedule, req.quality)
    return {
        "message": "已记住你的复习表现",
        "schedule": review_service.serialize_schedule(schedule),
        "next_review_at": schedule.next_review_at.isoformat() if schedule.next_review_at else None,
        "status": schedule.status,
    }


@router.post("/{schedule_id}/hint")
async def get_progressive_hint(
    schedule_id: int,
    level: int = Query(1, ge=1, le=3, description="披露层级：1关键词 → 2结构要点 → 3完整答案"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """渐进式披露提示：按需逐层展开，首次生成后缓存

    - level 1：只给关键词提示（回忆线索）
    - level 2：结构要点（答案骨架）
    - level 3：完整答案
    """
    schedule = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.id == schedule_id, ReviewSchedule.user_id == user.id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="复习计划不存在")

    hints = schedule.hints if isinstance(schedule.hints, list) else []
    if len(hints) < 3:
        hints = await _generate_hints(db, schedule)
        schedule.hints = hints
        db.commit()

    # 渐进式披露：只返回到请求的层级，高层级内容不下发
    return {
        "knowledge_point": schedule.knowledge_point,
        "level": level,
        "hint": hints[level - 1] if level <= len(hints) else "",
        "max_level": len(hints),
    }


async def _generate_hints(db: Session, schedule: ReviewSchedule) -> list[str]:
    """为知识点生成三层提示（LLM 生成，失败降级为知识图谱描述拼装）"""
    kp = schedule.knowledge_point
    meta = KP_BY_NAME.get(kp)
    desc = (meta or {}).get("description", "")
    memory_content = ""
    if schedule.memory_item_id:
        mem = db.query(MemoryItem).filter(MemoryItem.id == schedule.memory_item_id).first()
        if mem:
            memory_content = mem.content or mem.summary or ""

    try:
        raw = await _gen_hints_llm(kp)
        if raw and len(raw) == 3:
            return raw
    except Exception:
        pass

    # 降级：用知识点元数据 + 记忆内容拼装
    l1 = f"先回忆这是课程哪一章的内容？试着说出与「{kp}」相关的 2-3 个关键词。"
    l2 = desc or f"围绕「{kp}」的定义、过程和典型应用三个层面组织答案。"
    l3 = memory_content or desc or f"「{kp}」的完整讲解可回顾历史对话或教材对应章节。"
    return [l1, l2, l3]


async def _gen_hints_llm(kp: str) -> list[str] | None:
    """LLM 生成三层提示"""
    import json
    from app.services.llm import deepseek_llm
    prompt = f"""你是《计算机网络》课程的复习引导老师。为知识点「{kp}」生成渐进式复习提示（学生自测用）。

只返回 JSON 数组，恰好 3 个元素：
1. 第一个元素：一句话关键词提示（只给回忆线索，不能含答案本身，30字内）
2. 第二个元素：结构要点提示（答案骨架，3-5个要点，80字内）
3. 第三个元素：完整参考答案（150-250字，含核心定义、过程/机制、易错点）

示例格式：["提示1", "要点1；要点2；要点3", "完整答案..."]"""
    raw = await deepseek_llm.chat(
        [{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=600,
    )
    start, end = raw.find("["), raw.rfind("]") + 1
    if start < 0 or end <= start:
        return None
    data = json.loads(raw[start:end])
    if isinstance(data, list) and len(data) >= 3:
        return [str(x) for x in data[:3]]
    return None


@router.get("/memories")
def list_memories(
    limit: int = Query(50, ge=1, le=100),
    full: bool = Query(False, description="是否展开 L3 完整内容（渐进式披露，会员权益）"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """长期记忆库清单（渐进式披露：默认只给 L1 摘要，full=true 才返回全文）

    full 全文导出为会员权益，免费用户请求返回 403 并附升级引导。
    """
    from app.services.membership import is_member

    if full and not is_member(user):
        raise HTTPException(
            status_code=403,
            detail="记忆库全文导出为会员权益，开通会员可查看全部记忆详情",
        )
    items = (
        db.query(MemoryItem)
        .filter(MemoryItem.user_id == user.id, MemoryItem.status == "active")
        .order_by(MemoryItem.updated_at.desc())
        .limit(limit)
        .all()
    )
    return [memory_service.serialize_memory(m, full=full) for m in items]


@router.post("/memories/{memory_id}/archive")
def archive_memory(
    memory_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """归档一条长期记忆（用户主动管理；归档后不再参与检索，可联系管理员恢复）"""
    mem = (
        db.query(MemoryItem)
        .filter(MemoryItem.id == memory_id, MemoryItem.user_id == user.id)
        .first()
    )
    if not mem:
        raise HTTPException(status_code=404, detail="记忆不存在")
    mem.status = "archived"
    db.commit()
    return {"message": f"已归档记忆「{mem.key}」", "id": mem.id}


# ---------- v3.2：AI 快速自测 ----------

@router.post("/{schedule_id}/quiz")
async def generate_self_quiz(
    schedule_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """AI 出一道快速自测题（生成后缓存到 self_quiz，同一计划不重复出题）"""
    schedule = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.id == schedule_id, ReviewSchedule.user_id == user.id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="复习计划不存在")

    quiz = schedule.self_quiz if isinstance(schedule.self_quiz, dict) and schedule.self_quiz.get("question") else None
    if not quiz:
        quiz = await _gen_self_quiz(schedule.knowledge_point)
        schedule.self_quiz = {**quiz, "created_at": datetime.utcnow().isoformat()}
        db.commit()

    # 渐进式披露：先只给题干，参考答案由前端在用户回忆后调 reveal 拿
    return {"knowledge_point": schedule.knowledge_point, "question": quiz["question"]}


@router.post("/{schedule_id}/quiz/reveal")
def reveal_self_quiz(
    schedule_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """揭晓自测题参考答案"""
    schedule = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.id == schedule_id, ReviewSchedule.user_id == user.id)
        .first()
    )
    if not schedule or not (schedule.self_quiz or {}).get("question"):
        raise HTTPException(status_code=404, detail="尚未生成自测题")
    return {"reference": schedule.self_quiz.get("reference", "")}


class QuizAnswerRequest(BaseModel):
    recalled: bool  # true 答对 / false 答错


@router.post("/{schedule_id}/quiz/answer")
def answer_self_quiz(
    schedule_id: int,
    req: QuizAnswerRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """提交自测结果：答对→quality 5，答错→quality 1，复用 SM-2 更新复习计划"""
    schedule = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.id == schedule_id, ReviewSchedule.user_id == user.id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="复习计划不存在")

    quality = 5 if req.recalled else 1
    review_service.apply_review_result(db, schedule, quality)
    try:
        from app.services.footprint import record_action
        record_action(db, user.id, "quiz", knowledge_point=schedule.knowledge_point,
                      detail={"source": "review_self_quiz", "recalled": req.recalled})
    except Exception:
        pass
    return {
        "recalled": req.recalled,
        "quality": quality,
        "next_review_at": schedule.next_review_at.isoformat() if schedule.next_review_at else None,
        "status": schedule.status,
        "interval_days": schedule.interval_days,
    }


async def _gen_self_quiz(kp: str) -> dict:
    """LLM 生成一道该知识点的快速自测题；失败降级为通用回忆问题"""
    import json as _json
    from app.services.llm import deepseek_llm

    prompt = f"""你是《计算机网络》课程的复习测验老师。为知识点「{kp}」出一道快速自测题。

只返回 JSON（不要其他文字）：
{{"question": "一道能检验是否真正掌握的简答题/解释题题干（60字内，不要选择题）", "reference": "参考答案要点（100字内）"}}"""
    try:
        raw = await deepseek_llm.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=400,
        )
        start, end = raw.find("{"), raw.rfind("}") + 1
        if start >= 0 and end > start:
            data = _json.loads(raw[start:end])
            if data.get("question") and data.get("reference"):
                return {"question": data["question"], "reference": data["reference"]}
    except Exception:
        pass
    # 降级：不用 LLM 也能自测
    return {
        "question": f"请用自己的话完整讲述「{kp}」的核心概念与过程，并说出一个常见误区。",
        "reference": "参考课程讲解与教材对应章节要点。",
    }
