"""长期记忆表 — 记忆的储存与按需提取（渐进式披露）"""
from datetime import datetime
from sqlalchemy import String, DateTime, Integer, ForeignKey, JSON, Text, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class MemoryItem(Base):
    """一条长期记忆：对话中沉淀的知识点/易错点/用户事实/偏好

    渐进式披露三层：
    - L1 summary   一句话摘要（默认注入上下文的层级）
    - L2 keywords  关键词要点（用户追问时展开）
    - L3 content   完整内容（强相关时才全文注入）
    """
    __tablename__ = "memory_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    # 记忆类型：knowledge(知识点学习) | mistake(易错点) | fact(用户事实) | preference(学习偏好)
    memory_type: Mapped[str] = mapped_column(String(20), default="knowledge")
    # 记忆主题键（如知识点名称），用于去重合并
    key: Mapped[str] = mapped_column(String(200), default="", index=True)

    # L1 一句话摘要 / L3 完整内容
    summary: Mapped[str] = mapped_column(String(500), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    # L2 关键词列表
    keywords: Mapped[list] = mapped_column(JSON, default=list)

    # 重要度 1-5（检索加权用）
    importance: Mapped[int] = mapped_column(Integer, default=3)

    # 按需提取统计：被回忆次数越多，说明该记忆越常被使用
    access_count: Mapped[int] = mapped_column(Integer, default=0)
    last_accessed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    # active 正常 | archived 归档（不再参与检索）
    status: Mapped[str] = mapped_column(String(20), default="active")

    # 来源对话（便于回溯"这条记忆是哪次对话存的"）
    source_session: Mapped[str] = mapped_column(String(64), default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


Index("ix_memory_items_user_status", MemoryItem.user_id, MemoryItem.status)
