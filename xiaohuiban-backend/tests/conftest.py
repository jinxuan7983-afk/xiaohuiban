"""pytest 共享 fixtures"""
import os
import sys
from pathlib import Path

import pytest

# 测试环境变量：强制使用 SQLite 内存数据库，避免污染开发库
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_xiaohuiban.db")
os.environ.setdefault("JWT_SECRET", "test-secret-only-for-pytest")
os.environ.setdefault("DEEPSEEK_API_KEY", "")  # 测试不实际调用 LLM


@pytest.fixture(scope="session")
def project_root():
    return Path(__file__).resolve().parent.parent


@pytest.fixture
def db_session():
    """每个测试函数独立的数据库 session（测试后回滚）"""
    from app.core.database import SessionLocal
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
