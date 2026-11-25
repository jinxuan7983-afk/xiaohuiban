"""学习路径接口"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.user import User
from app.models.learning_path import LearningPath
from app.utils.auth import get_current_user

router = APIRouter(prefix="/api/path", tags=["学习路径"])


@router.get("")
def list_paths(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    paths = db.query(LearningPath).filter(LearningPath.user_id == user.id).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "course": p.course,
            "progress": p.progress,
            "steps_count": len(p.steps),
            "created_at": p.created_at.isoformat(),
        }
        for p in paths
    ]


@router.get("/{path_id}")
def get_path(
    path_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(LearningPath).filter(
        LearningPath.id == path_id, LearningPath.user_id == user.id
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="路径不存在")
    return {
        "id": p.id,
        "name": p.name,
        "course": p.course,
        "steps": p.steps,
        "progress": p.progress,
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.put("/{path_id}/progress")
def update_progress(
    path_id: int,
    data: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """更新路径步骤状态；步骤标记为完成时自动联动遗忘曲线复习计划"""
    p = db.query(LearningPath).filter(
        LearningPath.id == path_id, LearningPath.user_id == user.id
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="路径不存在")

    old_status = {s.get("order"): s.get("status") for s in (p.steps or []) if isinstance(s, dict)}

    if "steps" in data:
        p.steps = data["steps"]
    if "progress" in data:
        p.progress = data["progress"]

    # 完成联动：新完成的步骤 → 知识点纳入复习计划 + 学习足迹
    completed_now: list[str] = []
    if "steps" in data and isinstance(data["steps"], list):
        for step in data["steps"]:
            if not isinstance(step, dict):
                continue
            if step.get("status") == "completed" and old_status.get(step.get("order")) != "completed":
                completed_now.append(str(step.get("topic", "")))
                from app.services.review_service import schedule_for_knowledge
                from app.services.footprint import record_action
                for kp in (step.get("knowledge_points") or [step.get("topic", "")])[:3]:
                    if kp:
                        try:
                            schedule_for_knowledge(db, user.id, str(kp), source="manual")
                        except ValueError:
                            pass
                topic = str(step.get("topic", ""))
                try:
                    record_action(db, user.id, "complete", knowledge_point=topic,
                                  detail={"path_id": p.id, "step_order": step.get("order")})
                except Exception:
                    pass
        # progress 未显式提供时按完成占比重算
        if "progress" not in data and data["steps"]:
            done = sum(1 for s in data["steps"] if isinstance(s, dict) and s.get("status") == "completed")
            p.progress = round(done / len(data["steps"]), 4)

    db.commit()
    return {
        "message": "进度更新成功",
        "just_completed": [t for t in completed_now if t],
        "progress": p.progress,
        "scheduled_for_review": len(completed_now) > 0,
    }
