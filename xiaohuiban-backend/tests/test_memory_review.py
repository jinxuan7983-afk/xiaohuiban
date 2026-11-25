"""长期记忆 + 遗忘曲线复习系统 测试

覆盖：
- SM-2 算法：ease 更新、间隔增长、遗忘重置、掌握判定
- 复习计划：创建/刷新幂等、到期查询、保持率衰减、API 结果提交
- 长期记忆：提取降级、去重合并、按需检索排序、渐进式披露上下文
- API：hint 三层提示（无 LLM 降级）、stats/due/schedule 烟雾测试
"""
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, ".")

# conftest 已设置测试环境变量（SQLite + 空 DEEPSEEK_API_KEY）


@pytest.fixture(scope="module")
def app_client():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import SessionLocal, Base, engine

    Base.metadata.create_all(bind=engine)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def no_chroma(monkeypatch):
    """屏蔽 ChromaDB，检索降级为纯关键词，保证测试确定性"""
    import app.core.database as db_mod
    monkeypatch.setattr(db_mod, "_chroma_client", None)


@pytest.fixture
def user_id(app_client):
    import uuid
    from app.core.database import SessionLocal
    from app.models.user import User
    db = SessionLocal()
    try:
        u = User(username=f"mem_rev_{uuid.uuid4().hex[:10]}", password_hash="x")
        db.add(u)
        db.commit()
        return u.id
    finally:
        db.close()


# ---------- SM-2 纯算法 ----------

def test_next_ease_bounds():
    from app.services.review_service import next_ease, MIN_EASE

    assert next_ease(2.5, 5) > 2.5, "满分应提升 ease"
    assert next_ease(2.5, 3) < 2.5, "及格线应轻微下调"
    assert next_ease(1.2, 0) == MIN_EASE, "不应低于下限"


def test_next_interval_progression():
    from app.services.review_service import next_interval

    assert next_interval(0, 1.0, 2.5) == 1.0
    assert next_interval(1, 1.0, 2.5) == 3.0
    assert next_interval(2, 3.0, 2.5) == 6.0
    assert next_interval(3, 6.0, 2.5) == 15.0
    assert next_interval(4, 15.0, 2.5) == 37.5


def test_schedule_created_with_1day_interval(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "TCP 连接管理", source="chat")
        assert sch.id is not None
        assert sch.interval_days == 1.0
        assert sch.ease_factor == 2.5
        # 首次复习应在 1 天后
        assert sch.next_review_at > datetime.utcnow() + timedelta(hours=23)
        assert sch.next_review_at < datetime.utcnow() + timedelta(days=2)
    finally:
        db.close()


def test_schedule_refresh_is_idempotent(app_client, user_id, no_chroma):
    """重复学习同一知识点不应重置复习进度"""
    from app.core.database import SessionLocal
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "TCP 可靠传输")
        sch.repetitions = 3
        sch.interval_days = 15
        sch.review_count = 3
        db.commit()

        sch2 = review_service.schedule_for_knowledge(db, user_id, "TCP 可靠传输")
        assert sch2.id == sch.id
        assert sch2.repetitions == 3, "复习进度不应被重置"
        assert sch2.interval_days == 15
    finally:
        db.close()


def test_review_pass_grows_interval(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "子网划分与CIDR")
        review_service.apply_review_result(db, sch, 5, now=datetime.utcnow())
        assert sch.repetitions == 1
        assert sch.interval_days == 3.0
        assert sch.next_review_at > datetime.utcnow()

        review_service.apply_review_result(db, sch, 4, now=datetime.utcnow())
        assert sch.repetitions == 2
        assert sch.interval_days == 6.0
        assert sch.lapse_count == 0
    finally:
        db.close()


def test_review_lapse_resets(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "TCP 拥塞控制")
        review_service.apply_review_result(db, sch, 5)
        review_service.apply_review_result(db, sch, 5)
        assert sch.interval_days == 6.0

        # 遗忘（quality < 3）→ 间隔重置、lapse+1、进度清零
        review_service.apply_review_result(db, sch, 1)
        assert sch.repetitions == 0
        assert sch.lapse_count == 1
        assert sch.interval_days == 1.0
        assert sch.status == "learning"
    finally:
        db.close()


def test_mastery_after_5_passes(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "局域网与交换机")
        for _ in range(6):
            review_service.apply_review_result(db, sch, 5)
        assert sch.status == "mastered", "连续通过且间隔≥30天应判定掌握"
        assert sch.interval_days >= 30
    finally:
        db.close()


def test_due_reviews_and_retention(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import review_service
    from app.models.review import ReviewSchedule

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "HTTP 与 HTTPS")
        # 未到期
        assert sch.knowledge_point not in [s.knowledge_point for s in review_service.get_due_reviews(db, user_id)]
        # 回拨到期时间（多留 5 分钟余量，避免执行耗时的取整误差）→ 到期
        sch.next_review_at = datetime.utcnow() - timedelta(days=2) - timedelta(minutes=5)
        db.commit()
        due = review_service.get_due_reviews(db, user_id)
        assert sch.knowledge_point in [s.knowledge_point for s in due]
        assert review_service.days_overdue(sch) == 2

        # 保持率：刚学习完为 1.0（100%），随时间指数衰减
        r_now = review_service.retention(sch)
        assert 0 < r_now <= 1
    finally:
        db.close()


def test_serializer_fields(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "域名系统 DNS")
        data = review_service.serialize_schedule(sch)
        for key in ["id", "knowledge_point", "retention", "days_overdue", "next_review_at", "status"]:
            assert key in data
    finally:
        db.close()


# ---------- 长期记忆 ----------

async def test_extract_memory_fallback_without_llm(app_client, user_id, no_chroma):
    """LLM 不可用时：降级为知识点直存"""
    from app.core.database import SessionLocal
    from app.services import memory_service

    db = SessionLocal()
    try:
        saved = await memory_service.extract_and_save(
            db, user_id, "sess_test",
            question="什么是三次握手？",
            answer="三次握手是 TCP 建立连接的过程..." * 10,
            knowledge_points=["TCP 连接管理"],
        )
        assert len(saved) == 1
        assert saved[0].key == "TCP 连接管理"
        assert saved[0].memory_type == "knowledge"
    finally:
        db.close()


def test_memory_dedup_merge(app_client, user_id, no_chroma):
    """同 user+type+key 的记忆应合并：内容取长、关键词并集、重要度取高"""
    from app.core.database import SessionLocal
    from app.services import memory_service

    db = SessionLocal()
    try:
        m1 = memory_service.save_memory(
            db, user_id, "s1", "mistake", "子网划分与CIDR",
            summary="常把掩码位数算错", content="short", keywords=["掩码"], importance=3,
        )
        m2 = memory_service.save_memory(
            db, user_id, "s2", "mistake", "子网划分与CIDR",
            summary="第二次回顾", content="a much longer content this time",
            keywords=["CIDR"], importance=4,
        )
        assert m1.id == m2.id, "应去重为同一条"
        assert "掩码" in m2.keywords and "CIDR" in m2.keywords, "关键词应并集"
        assert m2.importance == 4, "重要度应取高"
        assert m2.content.startswith("a much longer"), "内容应取更长"
    finally:
        db.close()


def test_memory_retrieval_keyword_ranking(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.services import memory_service

    db = SessionLocal()
    try:
        memory_service.save_memory(
            db, user_id, "s1", "knowledge", "TCP 三次握手",
            summary="学过三次握手过程", content="x" * 100, keywords=["三次握手"], importance=5,
        )
        memory_service.save_memory(
            db, user_id, "s1", "knowledge", "域名系统 DNS",
            summary="学过 DNS 递归查询", content="y" * 100, keywords=["DNS"], importance=3,
        )
        scored = memory_service.retrieve_memories(db, user_id, "三次握手是什么")
        assert scored, "应至少命中一条"
        top_mem, top_score = scored[0]
        assert top_mem.key == "TCP 三次握手", "关键词强匹配应排最前"
        assert 0 < top_score <= 1.0
    finally:
        db.close()


def test_memory_context_progressive_disclosure(app_client, user_id, no_chroma):
    """强相关记忆展开全文（L3），弱相关只给摘要（L1）"""
    from app.core.database import SessionLocal
    from app.services import memory_service

    db = SessionLocal()
    try:
        mem = memory_service.save_memory(
            db, user_id, "s1", "knowledge", "TCP 三次握手",
            summary="一句话摘要", content="完整内容" * 30, keywords=["三次握手"], importance=5,
        )
        strong = [(mem, 0.95)]
        weak = [(mem, 0.30)]

        ctx_strong = memory_service.build_memory_context(strong)
        ctx_weak = memory_service.build_memory_context(weak)

        assert "[展开]" in ctx_strong and "完整内容" in ctx_strong
        assert "[摘要]" in ctx_weak
        assert "完整内容" not in ctx_weak, "弱相关不应下发全文"
    finally:
        db.close()


# ---------- 编排器辅助 ----------

def test_review_reminder_frequency_control(app_client, user_id):
    """同一用户当天只提醒一次"""
    from app.agents.orchestrator import orchestrator

    orchestrator._review_reminder_seen.clear()
    assert orchestrator._should_remind_review(user_id, "s1") is True
    assert orchestrator._should_remind_review(user_id, "s2") is False
    # 其他用户不受影响
    assert orchestrator._should_remind_review(user_id + 9999, "s1") is True


def test_review_reminder_text(app_client, user_id, no_chroma):
    from app.core.database import SessionLocal
    from app.agents.orchestrator import orchestrator
    from app.services import review_service

    db = SessionLocal()
    try:
        sch = review_service.schedule_for_knowledge(db, user_id, "ARP 与 ICMP")
        sch.next_review_at = datetime.utcnow() - timedelta(days=3)
        db.commit()
        text = orchestrator._build_review_reminder_text([sch])
        assert "ARP 与 ICMP" in text
        assert "记忆保持率" in text
    finally:
        db.close()


# ---------- API 烟雾测试 ----------

def _register_and_login(client, username="review_api_user"):
    client.post("/api/auth/register", json={"username": username, "password": "test123456"})
    resp = client.post("/api/auth/login", json={"username": username, "password": "test123456"})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_review_api_flow(app_client, no_chroma):
    """stats → 建计划 → hint 三层 → 提交结果 → 下次复习时间"""
    client = app_client
    token = _register_and_login(client, username="review_flow_user")
    headers = {"Authorization": f"Bearer {token}"}

    from app.core.database import SessionLocal
    from app.services import review_service
    from app.models.user import User

    db = SessionLocal()
    try:
        uid = db.query(User).filter(User.username == "review_flow_user").first().id
        sch = review_service.schedule_for_knowledge(db, uid, "三次握手")
        sch.next_review_at = datetime.utcnow() - timedelta(days=1)
        db.commit()
        sid = sch.id
    finally:
        db.close()

    # due
    r = client.get("/api/review/due", headers=headers)
    assert r.status_code == 200
    assert r.json()["count"] >= 1

    # stats
    r = client.get("/api/review/stats", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["due_today"] >= 1
    assert len(body["due_by_day"]) == 7

    # schedule
    r = client.get("/api/review/schedule", headers=headers)
    assert r.status_code == 200
    assert any(s["knowledge_point"] == "三次握手" for s in r.json())

    # hint 渐进式披露：三层逐步下发，LLM 不可用时走降级
    for level, expected_label in [(1, "提示"), (2, "要点/定义"), (3, "")]:
        r = client.post(f"/api/review/{sid}/hint", params={"level": level}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["level"] == level
        assert body["max_level"] == 3
        assert body["hint"], f"level {level} 应有提示内容"
    # level 3 应包含完整答案（降级场景为知识图谱描述/记忆内容）
    r3 = client.post(f"/api/review/{sid}/hint", params={"level": 3}, headers=headers)
    assert len(r3.json()["hint"]) >= 10

    # 提交复习结果
    r = client.post(f"/api/review/{sid}/result", json={"quality": 5}, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "learning"
    assert body["next_review_at"] > datetime.utcnow().isoformat()

    # 非法 quality
    r = client.post(f"/api/review/{sid}/result", json={"quality": 9}, headers=headers)
    assert r.status_code == 422


def test_review_api_auth_required(app_client):
    client = app_client
    r = client.get("/api/review/due")
    assert r.status_code in (401, 403), "未登录应被拒"


def test_review_api_isolation(app_client, no_chroma):
    """用户 A 的复习计划对用户 B 不可见"""
    client = app_client
    token_a = _register_and_login(client, username="iso_user_a")
    token_b = _register_and_login(client, username="iso_user_b")

    from app.core.database import SessionLocal
    from app.services import review_service
    from app.models.user import User

    db = SessionLocal()
    try:
        uid_a = db.query(User).filter(User.username == "iso_user_a").first().id
        sch = review_service.schedule_for_knowledge(db, uid_a, "TCP 流量控制")
        sch.next_review_at = datetime.utcnow() - timedelta(days=1)
        db.commit()
    finally:
        db.close()

    r = client.get("/api/review/due", headers={"Authorization": f"Bearer {token_b}"})
    assert r.json()["count"] == 0, "用户 B 不应看到用户 A 的复习计划"

    r = client.get("/api/review/due", headers={"Authorization": f"Bearer {token_a}"})
    assert r.json()["count"] == 1
