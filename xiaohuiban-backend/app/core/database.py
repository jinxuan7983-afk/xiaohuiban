from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.core.config import get_settings

settings = get_settings()

# SQLite 与 MySQL 连接参数不同：SQLite 需关闭同线程限制以适配 FastAPI 线程池，
# 且不支持 MySQL 风格的连接池大小参数。
_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
_engine_kwargs = {"echo": settings.DEBUG}
if _is_sqlite:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    _engine_kwargs.update({
        "pool_size": 10,
        "max_overflow": 20,
        "pool_pre_ping": True,
    })

engine = create_engine(settings.DATABASE_URL, **_engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency: yields a DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables. Called on startup."""
    Base.metadata.create_all(bind=engine)
    upgrade_schema()


def upgrade_schema():
    """轻量 schema 升级：为已存在的库补齐新增列（create_all 不会 ALTER）

    expected 按 {表名: {列名: DDL}} 组织，新表新列时在此登记即可，
    启动时对已存在的表缺列自动 ALTER 补齐（不存在的表由 create_all 建）。
    """
    from sqlalchemy import inspect, text

    expected = {
        "users": {
            "member_level": "VARCHAR(20) DEFAULT 'free'",
            "member_expire_at": "DATETIME",
            "member_updated_at": "DATETIME",
            # v3.1 学生认证 + 邀请返利
            "email": "VARCHAR(120) DEFAULT ''",
            "student_verified_at": "DATETIME",
            "invite_code": "VARCHAR(16) DEFAULT ''",
            "referred_by": "INTEGER",
        },
        "member_plans": {
            "student_price_cents": "INTEGER DEFAULT 0",
        },
        "review_schedules": {
            # v3.2 AI 快速自测缓存
            "self_quiz": "JSON",
        },
        "evaluation_reports": {
            # v3.2 下一步行动清单（此前 LLM 产出但未持久化）
            "next_steps": "JSON",
        },
    }
    try:
        insp = inspect(engine)
        tables = insp.get_table_names()
        with engine.begin() as conn:
            for table, cols in expected.items():
                if table not in tables:
                    continue  # 新库由 create_all 建，无需补列
                existing = {c["name"] for c in insp.get_columns(table)}
                for col, ddl in cols.items():
                    if col not in existing:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
                        print(f"[OK] {table} 表已补充列: {col}")
    except Exception as e:
        print(f"[WARN] schema 升级跳过（不影响新库）: {e}")


# ---- ChromaDB (向量数据库) ----
_chroma_client = None
_chroma_collection = None


def init_chroma():
    """Initialize ChromaDB persistent client and get/create the knowledge collection."""
    global _chroma_client, _chroma_collection
    import chromadb
    import os
    persist_dir = os.path.abspath(settings.CHROMA_PERSIST_DIR)
    os.makedirs(persist_dir, exist_ok=True)
    _chroma_client = chromadb.PersistentClient(path=persist_dir)
    _chroma_collection = _chroma_client.get_or_create_collection(
        name="knowledge_base",
        metadata={"description": "Course knowledge base for xiaohuiban RAG"}
    )
    print(f"[OK] ChromaDB initialized: {persist_dir} | collection=knowledge_base")
    return _chroma_collection


def get_chroma_collection():
    """Get the ChromaDB collection. Call after init_chroma()."""
    return _chroma_collection
