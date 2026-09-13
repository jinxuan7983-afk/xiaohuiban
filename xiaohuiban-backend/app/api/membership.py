"""会员制接口：套餐、下单、演示级支付、激活码兑换、权益查询"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.models.membership import MemberOrder
from app.utils.auth import get_current_user
from app.services import membership as svc

router = APIRouter(prefix="/api/membership", tags=["会员中心"])


class OrderRequest(BaseModel):
    plan_code: str
    pay_method: str = "mock"  # mock 演示支付 | alipay | wechat


class RedeemRequest(BaseModel):
    code: str


@router.get("/plans")
def plans(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """会员套餐列表（学生认证用户附带学生价与实际生效价）"""
    svc.ensure_plans(db)
    return {"items": svc.list_plans(db, student=svc.is_student(user))}


@router.get("/status")
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """当前用户会员状态与权益"""
    return svc.membership_status(db, user)


@router.get("/benefits")
def benefits(user: User = Depends(get_current_user)):
    """免费版 vs 会员版能力对比"""
    return {
        "current": "member" if svc.is_member(user) else "free",
        "free": svc.FREE_LIMITS,
        "member": svc.MEMBER_LIMITS,
        "compare": [
            {"item": "每日 AI 对话", "free": "20 次", "member": "不限次"},
            {"item": "每日资源生成", "free": "5 次", "member": "不限次"},
            {"item": "学习足迹回溯", "free": "最近 7 天", "member": "最近 365 天"},
            {"item": "学习热力图", "free": "仅日历", "member": "日历 + 强度分级"},
            {"item": "学习时段分布", "free": "不开放", "member": "24 小时分布"},
            {"item": "活跃时间线", "free": "最近 5 条", "member": "最近 200 条"},
            {"item": "月度趋势", "free": "不开放", "member": "近 12 个月"},
            {"item": "长期记忆容量", "free": "20 条", "member": "不限"},
            {"item": "对话内复习提醒", "free": "每次最多 3 条", "member": "完整清单"},
            {"item": "遗忘曲线对比分析", "free": "仅当前衰减曲线", "member": "复习前后对比"},
            {"item": "记忆库全文导出", "free": "不开放", "member": "支持"},
        ],
    }


# ---------- v3.1：学生认证 ----------

class StudentVerifyRequest(BaseModel):
    email: str


@router.post("/student/verify")
def student_verify(
    req: StudentVerifyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学生认证：校园邮箱（.edu/.edu.cn）认证后订阅享学生专属价（演示环境即时生效）"""
    try:
        svc.verify_student_email(db, user, req.email)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "message": "学生认证成功，订阅将自动享学生专属价",
        "email": user.email,
        "membership": svc.membership_status(db, user),
    }


# ---------- v3.1：打卡奖励 / 邀请返利 / 用量 ----------

@router.get("/rewards")
def rewards(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """连续打卡奖励：当前连续天数、各档位状态、奖励流水"""
    from app.services.footprint import compute_streak

    streak = compute_streak(db, user.id)
    tiers = [
        {
            "streak": s, "days": d,
            "achieved": streak >= s,
            "claimed": db.query(svc.MembershipReward).filter(
                svc.MembershipReward.user_id == user.id,
                svc.MembershipReward.reward_type == f"streak_{s}",
            ).first() is not None,
        }
        for s, d in svc.STREAK_REWARDS
    ]
    next_tier = next(({"streak": s, "days": d} for s, d in svc.STREAK_REWARDS if streak < s), None)
    return {
        "current_streak": streak,
        "next_tier": next_tier,
        "tiers": tiers,
        "items": svc.list_rewards(db, user),
    }


@router.get("/invite")
def invite(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """我的邀请码与返利详情"""
    return svc.invite_summary(db, user)


@router.get("/usage")
def usage(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """今日配额用量（免费版展示剩余次数，会员显示不限）"""
    return svc.get_usage(db, user)


@router.post("/orders", status_code=201)
def create_order(
    req: OrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """创建会员订单（待支付）"""
    svc.ensure_plans(db)
    try:
        order = svc.create_order(db, user, req.plan_code, req.pay_method)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"order": svc.order_to_dict(order), "message": "订单已创建，请完成支付"}


@router.post("/orders/{order_no}/pay")
def pay_order(
    order_no: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """演示级支付：模拟支付网关回调，支付成功即开通会员

    商用环境应替换为真实支付回调（验签 + 幂等 + 异步通知）。
    """
    try:
        return svc.pay_order(db, user, order_no)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/orders/{order_no}/cancel")
def cancel_order(
    order_no: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        order = svc.cancel_order(db, user, order_no)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"order": svc.order_to_dict(order), "message": "订单已取消"}


@router.get("/orders")
def list_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """我的订单（查询时顺手把超时未支付订单置为已取消）"""
    svc.expire_stale_orders(db, user_id=user.id)
    orders = (
        db.query(MemberOrder)
        .filter(MemberOrder.user_id == user.id)
        .order_by(MemberOrder.created_at.desc())
        .limit(50)
        .all()
    )
    return {"items": [svc.order_to_dict(o) for o in orders]}


@router.post("/redeem")
def redeem(
    req: RedeemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """激活码兑换会员"""
    try:
        return svc.redeem_code(db, user, req.code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
