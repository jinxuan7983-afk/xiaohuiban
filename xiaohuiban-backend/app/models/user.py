"""用户表"""
from __future__ import annotations

from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # ---- 会员制（免费增值 + 订阅解锁学习足迹分析）----
    # free | monthly | quarterly | yearly
    member_level: Mapped[str] = mapped_column(String(20), default="free", index=True)
    member_expire_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    member_updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    # ---- 学生认证（校园专属价）----
    email: Mapped[str] = mapped_column(String(120), default="", index=True)
    # 校园邮箱（.edu/.edu.cn）认证通过时间；NULL=未认证
    student_verified_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    # ---- 邀请返利 ----
    # 每个用户的专属邀请码（注册时生成）
    invite_code: Mapped[str] = mapped_column(String(16), default="", index=True)
    # 邀请人的 user_id（注册时通过邀请码建立）
    referred_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=True)

    # relationships
    profile: Mapped[StudentProfile] = relationship(back_populates="user", uselist=False)
    chat_histories: Mapped[list[ChatHistory]] = relationship(back_populates="user")
    evaluation_reports: Mapped[list[EvaluationReport]] = relationship(back_populates="user")
