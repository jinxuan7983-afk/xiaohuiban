"""课程讲义接口 — 内置图文学习资料（文字+SVG 图解，对全部会员等级开放）"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.utils.auth import get_current_user
from app.content import LECTURES, SLUG_TO_NAME, get_ordered_list
from app.services.footprint import record_action

router = APIRouter(prefix="/api/lectures", tags=["课程讲义"])


@router.get("")
def list_lectures(user: User = Depends(get_current_user)):
    """全部讲义元信息（按章节顺序，含前后篇导航），不含正文"""
    return get_ordered_list()


@router.get("/{slug}")
def get_lecture(
    slug: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """讲义正文；阅读自动计入学习足迹（view），供画像与评估统计"""
    name = SLUG_TO_NAME.get(slug)
    if not name:
        raise HTTPException(status_code=404, detail="讲义不存在")
    lec = LECTURES[name]
    ordered = get_ordered_list()
    idx = next(i for i, m in enumerate(ordered) if m["slug"] == slug)
    record_action(db, user.id, "view", knowledge_point=name, detail={"source": "lecture"})
    return {**ordered[idx], "content": lec["content"], "diagrams": lec["diagrams"]}


@router.post("/{slug}/mark-learned")
def mark_learned(
    slug: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """标记已学（complete 行为），喂给学习画像与评估报告"""
    name = SLUG_TO_NAME.get(slug)
    if not name:
        raise HTTPException(status_code=404, detail="讲义不存在")
    record_action(db, user.id, "complete", knowledge_point=name, detail={"source": "lecture"})
    return {"message": f"已标记《{name}》为已学", "knowledge_point": name}
