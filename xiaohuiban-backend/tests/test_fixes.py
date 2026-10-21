"""走查修复回归测试 — 验证本次修复项不回归

覆盖：
- 认证：access token 才可用于受保护接口；refresh token 被拒；sub 非法不抛 500
- 资源配额：免费用户每日资源生成 5 次后第 6 次拒绝
- 足迹上报：action 白名单校验
"""
import sys
from datetime import datetime

import pytest

sys.path.insert(0, ".")

# conftest 已设置测试环境变量（SQLite + 空 DEEPSEEK_API_KEY）


@pytest.fixture(scope="module")
def app_client():
    """启动一次应用（含 lifespan 初始化），返回 (client, db_session_factory)"""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import SessionLocal, Base, engine

    Base.metadata.create_all(bind=engine)
    with TestClient(app) as client:
        yield client


def _register_and_login(client, username="fix_user", password="test123456"):
    """注册并登录，返回 access_token / refresh_token"""
    client.post("/api/auth/register", json={"username": username, "password": password})
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["access_token"], data["refresh_token"]


# ---------- 认证修复 ----------

def test_refresh_token_cannot_access_protected_endpoint(app_client):
    """refresh token 不应被 get_current_user 接受"""
    client = app_client
    access, refresh = _register_and_login(client, username="fix_refresh_user")

    # access token 正常访问
    r = client.get("/api/profile", headers={"Authorization": f"Bearer {access}"})
    assert r.status_code == 200, f"access token 应可用: {r.status_code} {r.text}"

    # refresh token 应被拒（401）
    r2 = client.get("/api/profile", headers={"Authorization": f"Bearer {refresh}"})
    assert r2.status_code == 401, f"refresh token 不应能访问受保护接口: {r2.status_code}"


def test_malformed_sub_does_not_500(app_client):
    """token 的 sub 缺失/非法时应返回 401，而非 500"""
    client = app_client
    _access, _ = _register_and_login(client, username="fix_sub_user")

    # 用当前进程密钥签发一个无 sub 的 access token
    import jwt
    from datetime import timedelta
    from app.utils.auth import _JWT_SECRET
    from app.core.config import get_settings
    settings = get_settings()
    bad_token = jwt.encode(
        {"exp": datetime.utcnow() + timedelta(minutes=5), "type": "access"},
        _JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    r = client.get("/api/profile", headers={"Authorization": f"Bearer {bad_token}"})
    assert r.status_code == 401, f"无 sub 的 token 应返回 401，实际 {r.status_code}"


# ---------- 资源配额修复 ----------

def test_resource_quota_free_user_blocked_after_limit(app_client):
    """免费用户当日生成 5 次资源后，第 6 次应被拒绝"""
    from app.services.membership import check_resource_quota, FREE_LIMITS
    from app.models.user import User
    from app.models.resource import Resource, ResourceType, ResourceStatus
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        # 创建一个免费用户
        import uuid
        uname = f"quota_user_{uuid.uuid4().hex[:6]}"
        from app.utils.auth import hash_password
        user = User(username=uname, password_hash=hash_password("test123456"))
        db.add(user)
        db.commit()
        db.refresh(user)

        limit = FREE_LIMITS["daily_resource_quota"]  # 5
        # 填满配额
        for _ in range(limit):
            db.add(Resource(
                user_id=user.id,
                type=ResourceType.DOCUMENT,
                status=ResourceStatus.COMPLETED,
                title="t",
                content="",
            ))
        db.commit()

        q = check_resource_quota(db, user)
        assert q["allowed"] is False, f"用满 {limit} 次后应不允许，实际 {q}"
        assert q["limit"] == limit
        assert q["used"] == limit
    finally:
        db.close()


def test_resource_quota_member_unlimited(app_client):
    """会员用户资源配额不限"""
    from app.services.membership import check_resource_quota
    from app.models.user import User
    from app.core.database import SessionLocal
    from datetime import datetime, timedelta
    import uuid

    db = SessionLocal()
    try:
        uname = f"quota_member_{uuid.uuid4().hex[:6]}"
        from app.utils.auth import hash_password
        user = User(
            username=uname,
            password_hash=hash_password("test123456"),
            member_level="yearly",
            member_expire_at=datetime.utcnow() + timedelta(days=300),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        q = check_resource_quota(db, user)
        assert q["allowed"] is True
        assert q["is_member"] is True
    finally:
        db.close()


# ---------- 足迹 action 白名单 ----------

def test_footprint_track_rejects_unknown_action(app_client):
    """未知 action 应被 400 拒绝"""
    client = app_client
    access, _ = _register_and_login(client, username="fix_track_user")

    r = client.post(
        "/api/footprint/track",
        headers={"Authorization": f"Bearer {access}"},
        json={"action": "bogus_action", "knowledge_point": "", "detail": {}},
    )
    assert r.status_code == 400, f"未知 action 应返回 400，实际 {r.status_code}"


def test_footprint_track_accepts_known_action(app_client):
    """合法 action 应返回 201"""
    client = app_client
    access, _ = _register_and_login(client, username="fix_track_ok_user")

    r = client.post(
        "/api/footprint/track",
        headers={"Authorization": f"Bearer {access}"},
        json={"action": "view", "knowledge_point": "TCP 可靠传输", "detail": {"duration_seconds": 60}},
    )
    assert r.status_code == 201, f"合法 action 应返回 201，实际 {r.status_code}: {r.text}"
