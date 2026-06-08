"""遗忘曲线复习计划表 — 艾宾浩斯 + SM-2 算法"""
from datetime import datetime
from sqlalchemy import String, DateTime, Integer, Float, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class ReviewSchedule(Base):
    """一个知识点的复习计划（SM-2 间隔重复算法）

    核心字段语义：
    - repetitions: 连续通过的复习次数（遗忘后清零）
    - ease_factor: SM-2 难度系数，初始 2.5，评分高则增大、低则减小（下限 1.3）
    - interval_days: 当前复习间隔（天），通过后 = 上次间隔 × ease_factor
    - next_review_at: 下次应复习时间（到期则出现在提醒里）
    - hints: 渐进式披露三层提示缓存 ["关键词提示", "结构要点提示", "完整答案"]
    """
    __tablename__ = "review_schedules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    knowledge_point: Mapped[str] = mapped_column(String(200), index=True)
    # 关联的长期记忆（可选）
    memory_item_id: Mapped[int] = mapped_column(ForeignKey("memory_items.id"), nullable=True)

    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[float] = mapped_column(Float, default=1.0)
    next_review_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    last_reviewed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    review_count: Mapped[int] = mapped_column(Integer, default=0)
    lapse_count: Mapped[int] = mapped_column(Integer, default=0)

    # learning 学习中 | mastered 已掌握（间隔≥30天且连续通过≥5次）
    status: Mapped[str] = mapped_column(String(20), default="learning")

    # 学习事件来源：chat(对话学会) | quiz(做题) | manual(手动添加)
    source: Mapped[str] = mapped_column(String(20), default="chat")

    # 渐进式披露提示缓存（JSON list，LLM 首次生成后缓存）
    hints: Mapped[list] = mapped_column(JSON, default=list)
    # AI 快速自测缓存（JSON dict：{"question": 题干, "reference": 参考答案, "created_at": iso}）
    self_quiz: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
