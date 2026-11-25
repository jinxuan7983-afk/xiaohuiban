"""会员服务：套餐、权益、下单、演示级支付、激活码兑换、学生认证、打卡/邀请奖励

商业模型：免费增值（Freemium）+ 会员订阅（校园市场：学生认证专属价 + 连续打卡/邀请赚会员）。
- 免费用户：AI 对话 / 资源生成有每日配额，学习足迹仅开放最近 7 天，
  长期记忆容量 20 条（LRU 归档），对话内复习提醒最多 3 条。
- 会员用户：解除每日配额，解锁全时段学习足迹分析（热力图 / 时段分布 / 活跃时间线 / 月度趋势）、
  不限记忆容量、完整复习提醒与遗忘曲线对比、记忆库导出。
"""
from __future__ import annotations

import json
import random
import string
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.membership import MemberPlan, MemberOrder, RedeemCode, MembershipReward
from app.models.user import User
from app.models.chat_history import ChatHistory

# ---------- 权益定义 ----------
# 免费版与会员版的差异化能力，前端付费墙据此渲染
FREE_LIMITS = {
    "daily_chat_quota": 20,          # 每日 AI 对话次数
    "daily_resource_quota": 5,       # 每日资源生成次数
    "footprint_days": 7,             # 学习足迹可回溯天数
    "footprint_hourly": False,       # 学习时段分布
    "footprint_timeline": 5,         # 活跃时间线条数
    "footprint_monthly_trend": False,
    # v3.1：记忆/复习能力分层（会员 = 更大的"大脑容量"）
    "memory_limit": 20,              # 长期记忆容量（超出 LRU 归档最旧记忆）
    "review_reminder_limit": 3,      # 对话内遗忘曲线到期提醒条数
    "curve_compare": False,          # 复习中心"复习后预期"对比曲线
    "memory_export": False,          # 记忆库全文导出
}

MEMBER_LIMITS = {
    "daily_chat_quota": 999,
    "daily_resource_quota": 999,
    "footprint_days": 365,
    "footprint_hourly": True,
    "footprint_timeline": 200,
    "footprint_monthly_trend": True,
    "memory_limit": 9999,
    "review_reminder_limit": 999,
    "curve_compare": True,
    "memory_export": True,
}

# ---------- 运营玩法 ----------
# 连续打卡奖励：连续 N 天 → 奖励会员天数（幂等：每档只发一次）
STREAK_REWARDS: list[tuple[int, int]] = [(3, 1), (7, 3), (15, 7), (30, 15)]
# 邀请返利：好友通过邀请码注册，双方各得会员天数
INVITE_REWARD_DAYS = 3
# 订单惰性超时（分钟）：超时 pending 单在下次查询/下单/支付时自动取消
ORDER_TIMEOUT_MINUTES = 15
# 学生认证邮箱后缀
STUDENT_EMAIL_SUFFIXES = (".edu", ".edu.cn")

# ---------- 默认套餐 ----------
DEFAULT_PLANS = [
    {
        "code": "monthly",
        "name": "月度会员",
        "price_cents": 1900,
        "original_price_cents": 2900,
        "student_price_cents": 1200,
        "duration_days": 30,
        "subtitle": "适合期末冲刺，按月亮剑",
        "features": [
            "解锁全时段学习足迹分析（近 1 年）",
            "学习热力图 + 学习时段分布",
            "完整活跃时间线与月度趋势",
            "每日 AI 对话不限次",
            "每日资源生成不限次",
            "长期记忆不限容量 + 记忆库导出",
        ],
        "sort_order": 1,
    },
    {
        "code": "quarterly",
        "name": "季度会员",
        "price_cents": 4900,
        "original_price_cents": 8700,
        "student_price_cents": 3300,
        "duration_days": 90,
        "subtitle": "覆盖完整学期，性价比之选",
        "features": [
            "包含月度会员全部权益",
            "连续打卡与学习习惯洞察",
            "遗忘曲线对比分析与复习规划",
            "知识点掌握度回溯",
            "足迹报告一键导出",
        ],
        "sort_order": 2,
    },
    {
        "code": "yearly",
        "name": "年度会员",
        "price_cents": 15900,
        "original_price_cents": 34800,
        "student_price_cents": 9900,
        "duration_days": 365,
        "subtitle": "考研 / 保研长线备考首选",
        "features": [
            "包含季度会员全部权益",
            "全年学习轨迹永久留存",
            "优先体验新 Agent 能力",
            "专属学习规划调优",
        ],
        "sort_order": 3,
    },
]

# 演示用激活码（首次启动时写入，便于答辩现场一键开通）
DEFAULT_REDEEM_CODES = [
    "XHB-DEMO-MONTH",
    "XHB-DEMO-YEAR",
    "XHB2026",
]


def ensure_plans(db: Session) -> None:
    """套餐与演示激活码的幂等初始化（已存在但缺学生价的老套餐同步补齐）"""
    for p in DEFAULT_PLANS:
        existing = db.query(MemberPlan).filter(MemberPlan.code == p["code"]).first()
        if not existing:
            db.add(MemberPlan(**{**p, "features": json.dumps(p["features"], ensure_ascii=False)}))
        elif not existing.student_price_cents:
            existing.student_price_cents = p["student_price_cents"]
    for c in DEFAULT_REDEEM_CODES:
        if not db.query(RedeemCode).filter(RedeemCode.code == c).first():
            db.add(RedeemCode(code=c, plan_code="yearly" if "YEAR" in c or "2026" in c else "monthly",
                              duration_days=365 if "YEAR" in c or "2026" in c else 30))
    db.commit()


def list_plans(db: Session, student: bool = False) -> list[dict]:
    plans = (
        db.query(MemberPlan)
        .filter(MemberPlan.is_active.is_(True))
        .order_by(MemberPlan.sort_order.asc())
        .all()
    )
    return [plan_to_dict(p, student=student) for p in plans]


def plan_to_dict(p: MemberPlan, student: bool = False) -> dict:
    feats = p.features_list() if hasattr(p, "features_list") else []
    if not feats:
        try:
            feats = json.loads(p.features or "[]")
        except Exception:
            feats = []
    student_price = p.student_price_cents or 0
    return {
        "code": p.code,
        "name": p.name,
        "price": round(p.price_cents / 100, 2),
        "original_price": round(p.original_price_cents / 100, 2),
        "student_price": round(student_price / 100, 2) if student_price else None,
        # 当前用户实际支付价（学生认证后自动享学生价）
        "effective_price": round((student_price if student and student_price else p.price_cents) / 100, 2),
        "duration_days": p.duration_days,
        "subtitle": p.subtitle,
        "features": feats,
    }


def get_plan(db: Session, code: str) -> MemberPlan | None:
    return db.query(MemberPlan).filter(MemberPlan.code == code, MemberPlan.is_active.is_(True)).first()


def _gen_order_no() -> str:
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    rand = "".join(random.choices(string.digits, k=4))
    return f"XHB{ts}{rand}"


def is_member(user: User) -> bool:
    """会员是否有效（含过期判断）"""
    if not user or user.member_level == "free":
        return False
    if not user.member_expire_at:
        return False
    return user.member_expire_at > datetime.utcnow()


def membership_status(db: Session, user: User) -> dict:
    """当前用户的会员状态与权益快照"""
    now = datetime.utcnow()
    valid = is_member(user)
    days_left = 0
    if valid and user.member_expire_at:
        days_left = max(0, (user.member_expire_at - now).days)

    limits = dict(MEMBER_LIMITS) if valid else dict(FREE_LIMITS)
    return {
        "level": user.member_level if valid else "free",
        "is_member": valid,
        "expire_at": user.member_expire_at.isoformat() if (valid and user.member_expire_at) else None,
        "days_left": days_left,
        "limits": limits,
        "plan_name": _level_name(user.member_level) if valid else "免费版",
        "is_student": is_student(user),
        "email": getattr(user, "email", "") or "",
        "invite_code": getattr(user, "invite_code", "") or "",
    }


def _level_name(level: str) -> str:
    return {
        "monthly": "月度会员", "quarterly": "季度会员", "yearly": "年度会员",
        "reward": "奖励会员",
    }.get(level, "免费版")


def is_student(user: User) -> bool:
    """是否通过校园邮箱认证"""
    return bool(getattr(user, "student_verified_at", None))


def verify_student_email(db: Session, user: User, email: str) -> User:
    """学生认证：校园邮箱（.edu / .edu.cn）认证后订阅享学生专属价（演示环境即时生效）"""
    email = (email or "").strip().lower()
    if "@" not in email or len(email) < 6:
        raise ValueError("邮箱格式不正确")
    if not email.endswith(STUDENT_EMAIL_SUFFIXES):
        raise ValueError("请使用校园邮箱（以 .edu 或 .edu.cn 结尾）")
    user.email = email
    user.student_verified_at = datetime.utcnow()
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def limits_of(user: User) -> dict:
    return dict(MEMBER_LIMITS) if is_member(user) else dict(FREE_LIMITS)


def check_chat_quota(db: Session, user: User) -> dict:
    """每日对话配额检查（会员不限）"""
    limits = limits_of(user)
    quota = limits["daily_chat_quota"]
    if quota >= 999:
        return {"allowed": True, "used": 0, "limit": quota, "is_member": True}
    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    used = (
        db.query(ChatHistory)
        .filter(
            ChatHistory.user_id == user.id,
            ChatHistory.role == "user",
            ChatHistory.created_at >= start,
        )
        .count()
    )
    return {
        "allowed": used < quota,
        "used": used,
        "limit": quota,
        "is_member": False,
    }


def check_resource_quota(db: Session, user: User) -> dict:
    """每日资源生成配额检查（会员不限）

    走查补全：README 声明免费版每日资源生成 5 次，此前仅定义了常量未实现 enforcement，
    现按当日 resources 表创建数统计并返回是否允许继续生成。
    """
    limits = limits_of(user)
    quota = limits["daily_resource_quota"]
    if quota >= 999:
        return {"allowed": True, "used": 0, "limit": quota, "is_member": True}
    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    from app.models.resource import Resource
    used = (
        db.query(Resource)
        .filter(Resource.user_id == user.id, Resource.created_at >= start)
        .count()
    )
    return {
        "allowed": used < quota,
        "used": used,
        "limit": quota,
        "is_member": False,
    }


def grant_membership(db: Session, user: User, plan_code: str, duration_days: int) -> User:
    """开通或续期会员（未过期则在剩余时间上叠加）"""
    now = datetime.utcnow()
    base = user.member_expire_at if (user.member_expire_at and user.member_expire_at > now) else now
    user.member_expire_at = base + timedelta(days=duration_days)
    user.member_level = plan_code
    user.member_updated_at = now
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ---------- 奖励发放（打卡 / 邀请，均幂等） ----------

def grant_reward_days(db: Session, user: User, days: int) -> User:
    """发放奖励会员天数：已是付费会员则只延长有效期（不降级其套餐标识），否则标记为奖励会员"""
    now = datetime.utcnow()
    base = user.member_expire_at if (user.member_expire_at and user.member_expire_at > now) else now
    user.member_expire_at = base + timedelta(days=days)
    if not (user.member_level and user.member_level != "free"):
        user.member_level = "reward"
    user.member_updated_at = now
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def check_streak_reward(db: Session, user: User, current_streak: int) -> list[dict]:
    """连续打卡奖励（登录时调用；由调用方传入当前连续天数，避免与足迹服务循环依赖）

    规则见 STREAK_REWARDS；每档只发一次（membership_rewards 唯一约束兜底）。
    返回本次实际发放的奖励列表。
    """
    granted = []
    for streak_days, reward_days in STREAK_REWARDS:
        if current_streak < streak_days:
            continue
        rtype = f"streak_{streak_days}"
        if db.query(MembershipReward).filter(
            MembershipReward.user_id == user.id, MembershipReward.reward_type == rtype
        ).first():
            continue
        try:
            db.add(MembershipReward(
                user_id=user.id, reward_type=rtype, days_granted=reward_days,
                meta={"streak": streak_days},
            ))
            db.flush()
            grant_reward_days(db, user, reward_days)
            granted.append({"reward_type": rtype, "days": reward_days, "streak": streak_days})
        except IntegrityError:
            db.rollback()  # 并发重复领取兜底
    if granted:
        db.commit()
    return granted


def list_rewards(db: Session, user: User) -> list[dict]:
    """奖励发放流水"""
    rows = (
        db.query(MembershipReward)
        .filter(MembershipReward.user_id == user.id)
        .order_by(MembershipReward.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "reward_type": r.reward_type,
            "days_granted": r.days_granted,
            "meta": r.meta or {},
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


# ---------- 邀请返利 ----------

def gen_invite_code(db: Session) -> str:
    """生成 8 位唯一邀请码"""
    import uuid
    for _ in range(10):
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
        if not db.query(User).filter(User.invite_code == code).first():
            return code
    return uuid.uuid4().hex[:8].upper()


def ensure_invite_code(db: Session, user: User) -> str:
    """确保用户有邀请码（老用户首次访问时补发）"""
    if not getattr(user, "invite_code", ""):
        user.invite_code = gen_invite_code(db)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user.invite_code


def apply_register_referral(db: Session, invitee: User, invite_code: str) -> dict | None:
    """注册邀请返利：好友通过邀请码注册，双方各得 INVITE_REWARD_DAYS 天会员

    由注册流程在 invitee 落库后调用；返回奖励摘要（无有效邀请码返回 None）。
    """
    inviter = db.query(User).filter(User.invite_code == (invite_code or "").strip().upper()).first()
    if not inviter or inviter.id == invitee.id:
        return None

    invitee.referred_by = inviter.id
    db.flush()  # 会话为 autoflush=False：先落库再计数，保证"第 n 个邀请"编号正确
    invited_count = db.query(User).filter(User.referred_by == inviter.id).count()
    db.add_all([
        MembershipReward(
            user_id=inviter.id, reward_type=f"invite_{invited_count}",
            days_granted=INVITE_REWARD_DAYS, meta={"invitee": invitee.username},
        ),
        MembershipReward(
            user_id=invitee.id, reward_type="invite_welcome",
            days_granted=INVITE_REWARD_DAYS, meta={"inviter": inviter.username},
        ),
    ])
    db.flush()
    grant_reward_days(db, inviter, INVITE_REWARD_DAYS)
    grant_reward_days(db, invitee, INVITE_REWARD_DAYS)
    db.commit()
    db.refresh(invitee)
    return {
        "inviter": inviter.username,
        "days": INVITE_REWARD_DAYS,
        "message": f"邀请成功，你和 {inviter.username} 各获得 {INVITE_REWARD_DAYS} 天会员",
    }


def invite_summary(db: Session, user: User) -> dict:
    """我的邀请信息：邀请码、被邀请人数、奖励流水"""
    invited_count = db.query(User).filter(User.referred_by == user.id).count()
    rewards = [
        r for r in list_rewards(db, user) if r["reward_type"].startswith("invite")
    ]
    return {
        "invite_code": ensure_invite_code(db, user),
        "reward_days": INVITE_REWARD_DAYS,
        "invited_count": invited_count,
        "rewards": rewards,
    }


# ---------- 配额用量（前端可视化） ----------

def get_usage(db: Session, user: User) -> dict:
    """免费用户今日配额用量快照（会员显示不限）"""
    chat = check_chat_quota(db, user)
    resource = check_resource_quota(db, user)
    from app.models.memory import MemoryItem

    is_mem = chat["is_member"]
    mem_used = (
        db.query(MemoryItem)
        .filter(MemoryItem.user_id == user.id, MemoryItem.status == "active")
        .count()
    )
    mem_limit = MEMBER_LIMITS["memory_limit"] if is_mem else FREE_LIMITS["memory_limit"]
    return {
        "is_member": is_mem,
        "chat": {
            "used": chat["used"],
            "limit": chat["limit"],
            "remaining": None if is_mem else max(0, chat["limit"] - chat["used"]),
            "unlimited": is_mem,
        },
        "resource": {
            "used": resource["used"],
            "limit": resource["limit"],
            "remaining": None if is_mem else max(0, resource["limit"] - resource["used"]),
            "unlimited": is_mem,
        },
        "memory": {
            "used": mem_used,
            "limit": mem_limit,
            "remaining": None if is_mem else max(0, mem_limit - mem_used),
            "unlimited": is_mem,
        },
    }


# ---------- 订单健壮性 ----------

def expire_stale_orders(db: Session, user_id: int | None = None) -> int:
    """惰性取消超时未支付订单（演示环境无需定时任务，查询/下单/支付时顺手清理）"""
    cutoff = datetime.utcnow() - timedelta(minutes=ORDER_TIMEOUT_MINUTES)
    q = db.query(MemberOrder).filter(
        MemberOrder.status == "pending", MemberOrder.created_at < cutoff,
    )
    if user_id is not None:
        q = q.filter(MemberOrder.user_id == user_id)
    stale = q.all()
    for o in stale:
        o.status = "cancelled"
    if stale:
        db.commit()
    return len(stale)


def create_order(db: Session, user: User, plan_code: str, pay_method: str = "mock") -> MemberOrder:
    plan = get_plan(db, plan_code)
    if not plan:
        raise ValueError("套餐不存在或已下架")

    expire_stale_orders(db, user_id=user.id)

    # 学生认证用户自动享学生专属价
    amount = plan.price_cents
    if is_student(user) and plan.student_price_cents:
        amount = plan.student_price_cents

    order = MemberOrder(
        order_no=_gen_order_no(),
        user_id=user.id,
        plan_code=plan.code,
        plan_name=plan.name,
        amount_cents=amount,
        duration_days=plan.duration_days,
        status="pending",
        pay_method=pay_method,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def pay_order(db: Session, user: User, order_no: str) -> dict:
    """演示级支付：不做真实网关校验，支付即开通

    真实商用场景此处应替换为支付平台回调验签 + 幂等处理。
    """
    order = (
        db.query(MemberOrder)
        .filter(MemberOrder.order_no == order_no, MemberOrder.user_id == user.id)
        .first()
    )
    if not order:
        raise ValueError("订单不存在")
    if order.status == "paid":
        return {"order": order_to_dict(order), "message": "订单已支付", "membership": membership_status(db, user)}
    if order.status == "cancelled":
        raise ValueError("订单已取消（超时未支付或手动取消），请重新下单")

    now = datetime.utcnow()
    order.status = "paid"
    order.paid_at = now
    order.trade_no = f"MOCK{now.strftime('%Y%m%d%H%M%S')}{random.randint(1000, 9999)}"
    db.add(order)

    grant_membership(db, user, order.plan_code, order.duration_days)
    return {
        "order": order_to_dict(order),
        "message": "支付成功，会员已开通",
        "membership": membership_status(db, user),
    }


def cancel_order(db: Session, user: User, order_no: str) -> MemberOrder:
    order = (
        db.query(MemberOrder)
        .filter(MemberOrder.order_no == order_no, MemberOrder.user_id == user.id)
        .first()
    )
    if not order:
        raise ValueError("订单不存在")
    if order.status != "pending":
        raise ValueError("仅待支付订单可取消")
    order.status = "cancelled"
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def redeem_code(db: Session, user: User, code: str) -> dict:
    """激活码兑换会员（原子占用，防并发双花）"""
    rc = db.query(RedeemCode).filter(RedeemCode.code == code.strip().upper()).first()
    if not rc:
        raise ValueError("激活码无效")
    if rc.used_by is not None:
        raise ValueError("激活码已被使用")
    if rc.expires_at and rc.expires_at < datetime.utcnow():
        raise ValueError("激活码已过期")

    # 原子占用：仅当 used_by 仍为空时更新成功，消除"两人同时兑换同一码"的竞态窗口
    rows = (
        db.query(RedeemCode)
        .filter(RedeemCode.id == rc.id, RedeemCode.used_by.is_(None))
        .update({"used_by": user.id, "used_at": datetime.utcnow()}, synchronize_session=False)
    )
    db.commit()
    if rows == 0:
        raise ValueError("激活码已被使用")

    grant_membership(db, user, rc.plan_code, rc.duration_days)
    return {"message": f"兑换成功，已开通 {rc.duration_days} 天会员", "membership": membership_status(db, user)}


def order_to_dict(o: MemberOrder) -> dict:
    return {
        "order_no": o.order_no,
        "plan_code": o.plan_code,
        "plan_name": o.plan_name,
        "amount": round(o.amount_cents / 100, 2),
        "duration_days": o.duration_days,
        "status": o.status,
        "pay_method": o.pay_method,
        "trade_no": o.trade_no,
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "paid_at": o.paid_at.isoformat() if o.paid_at else None,
    }
