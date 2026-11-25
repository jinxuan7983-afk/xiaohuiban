"""会员功能加强（v3.1）测试

覆盖：学生认证与学生价、连续打卡奖励（幂等）、邀请返利（双方得会员）、
免费版记忆 LRU 归档、免费版复习提醒截断、订单惰性超时、激活码防双花、用量接口、权益分层。
"""
import sys
import uuid
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, ".")


@pytest.fixture(scope="module")
def app_client():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import SessionLocal, Base, engine

    Base.metadata.create_all(bind=engine)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def db():
    from app.core.database import SessionLocal
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _make_user(db, **kw) -> "User":
    from app.models.user import User
    u = User(username=f"vip_{uuid.uuid4().hex[:10]}", password_hash="x", **kw)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _register_and_login(client, username=None):
    username = username or f"vip_api_{uuid.uuid4().hex[:8]}"
    client.post("/api/auth/register", json={"username": username, "password": "test123456"})
    resp = client.post("/api/auth/login", json={"username": username, "password": "test123456"})
    assert resp.status_code == 200
    return resp.json()["access_token"]


# ---------- 学生认证与学生价 ----------

def test_student_verify_and_price(app_client, db):
    from app.services import membership as svc
    from app.services.course_knowledge import COURSE_NAME  # noqa: F401

    user = _make_user(db)
    # 非校园邮箱被拒
    with pytest.raises(ValueError):
        svc.verify_student_email(db, user, "foo@gmail.com")
    # 校园邮箱通过
    svc.verify_student_email(db, user, "stu@test.edu.cn")
    assert svc.is_student(user)

    plans = svc.list_plans(db, student=True)
    monthly = next(p for p in plans if p["code"] == "monthly")
    assert monthly["student_price"] == 12.0
    assert monthly["effective_price"] == 12.0, "学生认证用户应看到学生价"

    order = svc.create_order(db, user, "monthly")
    assert order.amount_cents == 1200, "下单应自动使用学生价"

    # 非学生用户仍按原价
    plain = _make_user(db)
    order2 = svc.create_order(db, plain, "monthly")
    assert order2.amount_cents == 1900


# ---------- 连续打卡奖励 ----------

def test_streak_reward_grant_and_idempotent(db):
    from app.services import membership as svc

    user = _make_user(db)
    granted = svc.check_streak_reward(db, user, current_streak=7)
    types = [g["reward_type"] for g in granted]
    assert types == ["streak_3", "streak_7"], "连续7天应补发3天档+7天档"
    total_days = sum(g["days"] for g in granted)
    assert total_days == 1 + 3

    expire = user.member_expire_at
    # 再次触发（幂等）：不应重复发放
    granted2 = svc.check_streak_reward(db, user, current_streak=7)
    assert granted2 == []
    db.refresh(user)
    assert user.member_expire_at == expire, "幂等发放不应再叠加天数"

    # 达到30天：补发15、30档
    granted3 = svc.check_streak_reward(db, user, current_streak=30)
    assert {g["reward_type"] for g in granted3} == {"streak_15", "streak_30"}


def test_rewards_api(app_client):
    client = app_client
    token = _register_and_login(client)
    headers = {"Authorization": f"Bearer {token}"}
    r = client.get("/api/membership/rewards", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert "current_streak" in body and len(body["tiers"]) == 4


# ---------- 邀请返利 ----------

def test_invite_referral_both_sides(db):
    from app.services import membership as svc

    inviter = _make_user(db)
    invitee = _make_user(db)
    svc.ensure_invite_code(db, inviter)

    result = svc.apply_register_referral(db, invitee, inviter.invite_code)
    assert result is not None
    assert result["days"] == svc.INVITE_REWARD_DAYS

    assert invitee.referred_by == inviter.id
    now = datetime.utcnow()
    # 邀请者：原本 free → 获得 3 天奖励会员
    assert inviter.member_expire_at > now
    # 被邀请者同样获得 3 天
    assert invitee.member_expire_at > now

    # 双方都留有奖励流水
    from app.models.membership import MembershipReward
    assert db.query(MembershipReward).filter(MembershipReward.user_id == inviter.id,
                                             MembershipReward.reward_type == "invite_1").first()
    assert db.query(MembershipReward).filter(MembershipReward.user_id == invitee.id,
                                             MembershipReward.reward_type == "invite_welcome").first()

    # 无效邀请码返回 None
    stranger = _make_user(db)
    assert svc.apply_register_referral(db, stranger, "NOTEXIST9") is None


def test_invite_register_via_api(app_client, db):
    """注册接口带邀请码：双方各得会员天数"""
    client = app_client
    inviter_name = f"vip_inv_{uuid.uuid4().hex[:8]}"
    token = _register_and_login(client, username=inviter_name)

    # 拿邀请码
    r = client.get("/api/membership/invite", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    code = r.json()["invite_code"]
    assert code

    # 新用户带邀请码注册
    new_name = f"vip_invited_{uuid.uuid4().hex[:8]}"
    r2 = client.post("/api/auth/register", json={
        "username": new_name, "password": "test123456", "invite_code": code,
    })
    assert r2.status_code == 201
    assert "3 天" in r2.json().get("referral_message", "")

    from app.models.user import User
    inviter = db.query(User).filter(User.username == inviter_name).first()
    invitee = db.query(User).filter(User.username == new_name).first()
    assert invitee.referred_by == inviter.id
    assert inviter.member_expire_at and inviter.member_expire_at > datetime.utcnow()
    assert invitee.member_expire_at > datetime.utcnow()


# ---------- 免费版记忆 LRU 归档 ----------

def test_free_memory_lru_archive(db):
    from app.services import memory_service
    from app.services.membership import FREE_LIMITS
    from app.models.memory import MemoryItem

    user = _make_user(db)
    limit = FREE_LIMITS["memory_limit"]  # 20

    # 先存 limit 条
    for i in range(limit):
        memory_service.save_memory(
            db, user.id, "s1", "knowledge", f"知识点{i}",
            summary=f"摘要{i}", content="x" * 50, keywords=[], importance=3,
        )
    active = db.query(MemoryItem).filter(
        MemoryItem.user_id == user.id, MemoryItem.status == "active"
    ).count()
    assert active == limit

    # 再存 1 条 → 最旧的被归档
    memory_service.save_memory(
        db, user.id, "s1", "knowledge", "新知识点",
        summary="最新", content="y" * 50, keywords=[], importance=3,
    )
    active_after = db.query(MemoryItem).filter(
        MemoryItem.user_id == user.id, MemoryItem.status == "active"
    ).count()
    assert active_after == limit, "免费版活跃记忆不应超过容量"
    assert not db.query(MemoryItem).filter(
        MemoryItem.user_id == user.id, MemoryItem.key == "知识点0", MemoryItem.status == "active"
    ).first(), "最旧的应被 LRU 归档"
    archived = db.query(MemoryItem).filter(
        MemoryItem.user_id == user.id, MemoryItem.key == "知识点0", MemoryItem.status == "archived"
    ).first()
    assert archived, "归档而非删除（升级后可恢复）"


# ---------- 免费版复习提醒截断 ----------

def test_free_review_reminder_truncation(app_client, db):
    from app.agents.orchestrator import orchestrator
    from app.services import review_service
    from app.services.membership import FREE_LIMITS

    user = _make_user(db)
    plans = []
    for i in range(6):
        sch = review_service.schedule_for_knowledge(db, user.id, f"截断测试点{i}")
        sch.next_review_at = datetime.utcnow() - timedelta(days=1) - timedelta(minutes=i)
        plans.append(sch)
    db.commit()

    limit = FREE_LIMITS["review_reminder_limit"]
    text = orchestrator._build_review_reminder_text(plans, reminder_limit=limit)
    assert f"你有 {len(plans)} 个知识点" in text
    assert "开通会员" in text
    assert f"截断测试点{limit}" not in text, "免费版只展示前 limit 条"

    # 会员视角：不截断
    full_text = orchestrator._build_review_reminder_text(plans, reminder_limit=999)
    assert "开通会员" not in full_text
    assert "截断测试点5" in full_text


# ---------- 订单惰性超时 ----------

def test_order_lazy_timeout(db):
    from app.services import membership as svc
    from app.models.membership import MemberOrder

    user = _make_user(db)
    order = svc.create_order(db, user, "monthly")
    assert order.status == "pending"

    # 伪造为超时订单（创建时间回拨 20 分钟 > 15 分钟超时线）
    order.created_at = datetime.utcnow() - timedelta(minutes=20)
    db.commit()

    n = svc.expire_stale_orders(db, user_id=user.id)
    assert n >= 1
    db.refresh(order)
    assert order.status == "cancelled"
    # 已超时的订单不能再支付
    with pytest.raises(ValueError):
        svc.pay_order(db, user, order.order_no)


# ---------- 激活码防双花 ----------

def test_redeem_code_no_double_spend(app_client, db):
    from app.services import membership as svc
    from app.models.membership import RedeemCode

    code_str = f"NO2SPEND{uuid.uuid4().hex[:4].upper()}"
    db.add(RedeemCode(code=code_str, plan_code="monthly", duration_days=30))
    db.commit()

    u1 = _make_user(db)
    u2 = _make_user(db)
    svc.redeem_code(db, u1, code_str)
    with pytest.raises(ValueError, match="已被使用"):
        svc.redeem_code(db, u2, code_str)


# ---------- 用量接口与权益分层 ----------

def test_usage_api_free_vs_member(app_client, db):
    client = app_client
    username = f"vip_usage_{uuid.uuid4().hex[:8]}"
    token = _register_and_login(client, username=username)
    headers = {"Authorization": f"Bearer {token}"}

    r = client.get("/api/membership/usage", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["is_member"] is False
    assert body["chat"]["limit"] == 20 and body["chat"]["unlimited"] is False
    assert body["memory"]["limit"] == 20

    # 升级为会员 → 不限量
    from app.models.user import User
    user = db.query(User).filter(User.username == username).first()
    user.member_level = "yearly"
    user.member_expire_at = datetime.utcnow() + timedelta(days=300)
    db.commit()

    r2 = client.get("/api/membership/usage", headers=headers)
    body2 = r2.json()
    assert body2["is_member"] is True
    assert body2["chat"]["unlimited"] is True
    assert body2["memory"]["unlimited"] is True


def test_memory_full_export_member_only(app_client):
    client = app_client
    token = _register_and_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    # 免费用户请求全文导出 → 403
    r = client.get("/api/review/memories?full=true", headers=headers)
    assert r.status_code == 403
    assert "会员" in r.json()["detail"]

    # 摘要模式正常
    r2 = client.get("/api/review/memories", headers=headers)
    assert r2.status_code == 200


def test_review_stats_curve_locked(app_client, db):
    from app.models.user import User

    client = app_client
    username = f"vip_curve_{uuid.uuid4().hex[:8]}"
    token = _register_and_login(client, username=username)
    headers = {"Authorization": f"Bearer {token}"}

    r = client.get("/api/review/stats", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["curve_locked"] is True, "免费版应锁定对比曲线"

    user = db.query(User).filter(User.username == username).first()
    user.member_level = "yearly"
    user.member_expire_at = datetime.utcnow() + timedelta(days=300)
    db.commit()

    r2 = client.get("/api/review/stats", headers=headers)
    assert r2.json()["curve_locked"] is False


def test_membership_status_includes_new_fields(app_client):
    client = app_client
    token = _register_and_login(client)
    r = client.get("/api/membership/status", headers={"Authorization": f"Bearer {token}"})
    body = r.json()
    assert "is_student" in body and "invite_code" in body
    assert body["invite_code"], "注册时应已生成邀请码"
