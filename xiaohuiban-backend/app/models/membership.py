"""会员制数据模型

四张表支撑「免费增值 + 会员订阅」商业模式：
- member_plans     会员套餐（月/季/年，含学生专属价）
- member_orders    会员订单（演示级支付：下单 → 模拟支付 → 自动开通）
- redeem_codes     激活码（答辩演示 / 渠道投放用，可离线开通会员）
- membership_rewards 会员奖励发放流水（打卡/邀请），unique(user_id, reward_type) 防重复领取
"""
from __future__ import annotations

from datetime import datetime
from sqlalchemy import String, DateTime, Integer, Boolean, ForeignKey, Text, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class MemberPlan(Base):
    """会员套餐"""

    __tablename__ = "member_plans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(50))
    # 价格单位：分（避免浮点误差）
    price_cents: Mapped[int] = mapped_column(Integer, default=0)
    original_price_cents: Mapped[int] = mapped_column(Integer, default=0)
    # 学生认证用户专属价（分）；0 表示不提供学生价
    student_price_cents: Mapped[int] = mapped_column(Integer, default=0)
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    subtitle: Mapped[str] = mapped_column(String(120), default="")
    # 权益列表 JSON 字符串：["全时段学习足迹分析", ...]
    features: Mapped[str] = mapped_column(Text, default="[]")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    def features_list(self) -> list:
        import json

        if isinstance(self.features, list):
            return self.features
        try:
            return json.loads(self.features or "[]")
        except Exception:
            return []


class MemberOrder(Base):
    """会员订单"""

    __tablename__ = "member_orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    plan_code: Mapped[str] = mapped_column(String(32))
    plan_name: Mapped[str] = mapped_column(String(50))
    amount_cents: Mapped[int] = mapped_column(Integer, default=0)
    duration_days: Mapped[int] = mapped_column(Integer, default=30)

    # pending 待支付 | paid 已支付 | cancelled 已取消
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    # mock 演示支付 | alipay | wechat | code 激活码
    pay_method: Mapped[str] = mapped_column(String(20), default="mock")
    trade_no: Mapped[str] = mapped_column(String(64), default="")

    paid_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RedeemCode(Base):
    """激活码（演示 / 渠道投放）"""

    __tablename__ = "redeem_codes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    plan_code: Mapped[str] = mapped_column(String(32))
    duration_days: Mapped[int] = mapped_column(Integer, default=30)

    used_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=True)
    used_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MembershipReward(Base):
    """会员奖励发放流水（连续打卡 / 邀请返利）

    reward_type 取值：streak_3 / streak_7 / streak_15 / streak_30 / invite_{n}（第 n 个邀请）
    unique(user_id, reward_type) 保证同一档奖励只发一次（幂等）
    """

    __tablename__ = "membership_rewards"
    __table_args__ = (
        UniqueConstraint("user_id", "reward_type", name="uq_reward_user_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reward_type: Mapped[str] = mapped_column(String(32))
    days_granted: Mapped[int] = mapped_column(Integer, default=0)
    # 发放上下文：{"streak": 7} / {"invited_user": "xxx"} 等
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
