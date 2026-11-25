"""核心功能 v3.2 测试

覆盖：真流式答疑事件序列与尾部副作用、路径步骤完成联动复习计划、
AI 自测题答对答错 SM-2 流转、记忆归档、知识图谱状态聚合、评估报告修复。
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


def _make_user(db, **kw):
    from app.models.user import User
    u = User(username=f"v32_{uuid.uuid4().hex[:10]}", password_hash="x", **kw)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _parse(raw: str) -> dict:
    from app.utils.sse import parse_sse_event
    return parse_sse_event(raw)


# ---------- 真流式答疑 ----------

@pytest.fixture
def mock_tutor_llm(monkeypatch):
    """mock LLM：chat 返回分类 JSON，chat_stream 逐段吐答案

    注意 patch 的是 orchestrator 内部创建的 TutorAgent 实例（非模块单例）。
    """
    from app.agents.orchestrator import orchestrator

    async def fake_chat(messages, **kw):
        text = " ".join(m.get("content", "") for m in messages)
        if "问题分类器" in text or "分类" in text:
            return '{"type": "concept", "knowledge_points": ["TCP 连接管理"], "difficulty": "基础"}'
        return "完整答案"

    async def fake_chat_stream(messages, **kw):
        for seg in ["三次握手", "是 TCP 建立连接的过程", "，共三步。"]:
            yield seg

    agent = orchestrator.tutor_agent
    monkeypatch.setattr(agent, "llm", type("M", (), {
        "chat": staticmethod(fake_chat),
        "chat_stream": staticmethod(fake_chat_stream),
    })())
    return agent


async def test_tutor_stream_events_and_side_effects(app_client, db, mock_tutor_llm, monkeypatch):
    """真流式：chunk 来自 chat_stream 逐段输出；尾部副作用（记忆/复习计划）正常触发"""
    from app.agents.orchestrator import orchestrator
    from app.models.review import ReviewSchedule
    from app.models.memory import MemoryItem

    # 记忆提取降级路径（不走真实 LLM）
    import app.services.memory_service as ms
    async def fake_extract(question, answer):
        return None
    monkeypatch.setattr(ms, "_extract_with_llm", fake_extract)
    monkeypatch.setattr(ms, "init_memory_collection", lambda: None)

    # RAG 校验脱离 Chroma 状态（测试库向量不稳定，恒返回高置信）
    from app.services.rag_validator import rag_validator

    class _FakeValidation:
        confidence = "high"
        total_claims = 2
        supported_claims = 2
        unsupported_claims = 0

    async def fake_validate(text, kps):
        return _FakeValidation()

    monkeypatch.setattr(rag_validator, "validate", fake_validate)

    # Chroma 屏蔽
    import app.core.database as db_mod
    monkeypatch.setattr(db_mod, "_chroma_client", None)

    user = _make_user(db)
    events = []
    async for raw in orchestrator._handle_tutor(
        "什么是三次握手？", [], {}, user.id, "sess_stream", db, memory_context="",
    ):
        ev = _parse(raw)
        if ev:
            events.append(ev)

    types = [e["type"] for e in events]
    assert "agent_status" in types
    # 逐段真流式：chunk 内容与 mock chat_stream 的分段一致（而非全文切片）
    chunks = [e["content"] for e in events if e["type"] == "chunk"]
    assert chunks == ["三次握手", "是 TCP 建立连接的过程", "，共三步。"]
    # 分类与 RAG 缓冲到答案之后重发
    assert types.index("tutor_analysis") > types.index("chunk")
    ta_event = next(e for e in events if e["type"] == "tutor_analysis")
    assert ta_event["knowledge_points"] == ["TCP 连接管理"]
    assert "review_scheduled" in types
    assert "done" in types

    # 尾部副作用：复习计划 + 降级记忆已入库
    assert db.query(ReviewSchedule).filter(
        ReviewSchedule.user_id == user.id, ReviewSchedule.knowledge_point == "TCP 连接管理"
    ).first()
    assert db.query(MemoryItem).filter(MemoryItem.user_id == user.id).first()


def test_parse_sse_event_malformed():
    from app.utils.sse import parse_sse_event
    assert parse_sse_event("not sse") == {}
    assert parse_sse_event("data: {bad json") == {}


# ---------- 路径步骤完成联动 ----------

def test_path_completion_links_review(app_client, db):
    from app.models.learning_path import LearningPath
    from app.models.review import ReviewSchedule
    from app.models.learning_record import LearningRecord

    user = _make_user(db)
    lp = LearningPath(
        user_id=user.id, name="测试路径", course="计算机网络",
        steps=[
            {"order": 1, "topic": "TCP 连接管理", "knowledge_points": ["TCP 连接管理"], "status": "pending"},
            {"order": 2, "topic": "TCP 可靠传输", "knowledge_points": ["TCP 可靠传输"], "status": "pending"},
        ],
        progress=0.0,
    )
    db.add(lp)
    db.commit()

    # 标记第 1 步完成
    steps = [
        {"order": 1, "topic": "TCP 连接管理", "knowledge_points": ["TCP 连接管理"], "status": "completed"},
        {"order": 2, "topic": "TCP 可靠传输", "knowledge_points": ["TCP 可靠传输"], "status": "pending"},
    ]
    # 直接调 API 层函数（归属校验等价于 owner 校验，TestClient 登录该用户的密码不可逆）
    from app.api.path import update_progress

    class _U:
        id = user.id

    result = update_progress(lp.id, {"steps": steps}, user=_U(), db=db)
    assert result["progress"] == 0.5, "重算进度应为 1/2"
    assert result["just_completed"] == ["TCP 连接管理"]

    sch = db.query(ReviewSchedule).filter(
        ReviewSchedule.user_id == user.id, ReviewSchedule.knowledge_point == "TCP 连接管理"
    ).first()
    assert sch is not None, "完成步骤应自动纳入复习计划"
    assert sch.source == "manual"
    rec = db.query(LearningRecord).filter(
        LearningRecord.user_id == user.id, LearningRecord.action == "complete"
    ).first()
    assert rec is not None, "完成步骤应写入学习足迹"

    # 重复提交完成状态 → 不重复建计划/足迹
    before = db.query(ReviewSchedule).count()
    update_progress(lp.id, {"steps": steps}, user=_U(), db=db)
    assert db.query(ReviewSchedule).count() == before


# ---------- AI 自测题 SM-2 流转 ----------

def test_self_quiz_flow(app_client, db, monkeypatch):
    from app.api.review import _gen_self_quiz
    from app.models.review import ReviewSchedule
    from app.services import review_service

    # mock LLM 出题失败 → 降级通用题
    async def fail_llm(*a, **kw):
        raise RuntimeError("no llm")
    monkeypatch.setattr("app.services.llm.deepseek_llm.chat", fail_llm)

    import asyncio
    quiz = asyncio.run(_gen_self_quiz("TCP 拥塞控制"))
    assert quiz["question"] and quiz["reference"]

    user = _make_user(db)
    sch = review_service.schedule_for_knowledge(db, user.id, "TCP 拥塞控制")
    sid = sch.id

    client = app_client
    username = user.username
    # 直连 API：注册同名密码不可行，用 token 生成工具
    from app.utils.auth import create_access_token
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}

    r = client.post(f"/api/review/{sid}/quiz", headers=headers)
    assert r.status_code == 200
    assert r.json()["question"]

    # 重复调用 → 缓存同一道题
    r2 = client.post(f"/api/review/{sid}/quiz", headers=headers)
    assert r2.json()["question"] == r.json()["question"]

    r3 = client.post(f"/api/review/{sid}/quiz/reveal", headers=headers)
    assert r3.status_code == 200
    assert r3.json()["reference"]

    # 答对 → SM-2 通过分支（间隔 1 → 3 天）
    r4 = client.post(f"/api/review/{sid}/quiz/answer", json={"recalled": True}, headers=headers)
    body = r4.json()
    assert body["quality"] == 5 and body["interval_days"] == 3.0
    assert body["next_review_at"] > datetime.utcnow().isoformat()

    # 答错 → 重置回 1 天
    r5 = client.post(f"/api/review/{sid}/quiz/answer", json={"recalled": False}, headers=headers)
    body5 = r5.json()
    assert body5["quality"] == 1 and body5["interval_days"] == 1.0


# ---------- 记忆归档 ----------

def test_memory_archive(app_client, db):
    from app.services import memory_service
    from app.models.memory import MemoryItem
    from app.utils.auth import create_access_token

    user = _make_user(db)
    mem = memory_service.save_memory(
        db, user.id, "s", "knowledge", "子网划分与CIDR",
        summary="摘要", content="内容", keywords=[], importance=3,
    )
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    client = app_client

    r = client.post(f"/api/review/memories/{mem.id}/archive", headers=headers)
    assert r.status_code == 200
    db.refresh(mem)
    assert mem.status == "archived"

    # 归档后不出现在活跃清单
    r2 = client.get("/api/review/memories", headers=headers)
    assert all(item["id"] != mem.id for item in r2.json())

    # 他人不可归档
    other = _make_user(db)
    r3 = client.post(f"/api/review/memories/{mem.id}/archive",
                     headers={"Authorization": f"Bearer {create_access_token(other.id)}"})
    assert r3.status_code == 404


# ---------- 知识图谱状态聚合 ----------

def test_knowledge_graph_status(app_client, db):
    from app.models.review import ReviewSchedule
    from app.services import memory_service, review_service
    from app.utils.auth import create_access_token

    user = _make_user(db)
    # 一个已掌握、一个学习中、一个薄弱（mistake 记忆）
    m1 = review_service.schedule_for_knowledge(db, user.id, "TCP 连接管理")
    m1.status = "mastered"
    m2 = review_service.schedule_for_knowledge(db, user.id, "域名系统 DNS")
    memory_service.save_memory(db, user.id, "s", "mistake", "TCP 拥塞控制",
                               summary="总搞混四个算法", content="", keywords=[], importance=4)

    client = app_client
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    r = client.get("/api/knowledge-graph/status", headers=headers)
    assert r.status_code == 200
    body = r.json()
    by_name = {n["name"]: n for n in body["nodes"]}
    assert len(body["nodes"]) == 23
    assert by_name["TCP 连接管理"]["state"] == "mastered"
    assert by_name["域名系统 DNS"]["state"] == "learning"
    assert by_name["域名系统 DNS"]["state_label"].startswith("学习中")
    assert by_name["TCP 拥塞控制"]["state"] == "weak"
    assert by_name["HTTP 与 HTTPS"]["state"] == "new"
    assert body["state_count"]["mastered"] == 1


# ---------- 评估修复回归 ----------

def test_report_text_and_next_steps(app_client, db):
    from app.api.evaluation import _report_to_text

    report = {
        "summary": {"overall_score": 78, "growth_trend": "上升"},
        "strengths": [{"area": "活跃度", "description": "连续打卡"}],
        "weaknesses": [{"area": "TCP 拥塞控制", "description": "四算法易混"}],
        "recommendations": [{"content": "完成拥塞控制专项练习"}],
        "next_steps": [{"priority": "P1", "action": "复习 TCP 拥塞控制", "reason": "保持率已低于 40%"}],
    }
    text = _report_to_text(report)
    assert "78" in text and "下一步行动" in text and "P1" in text

    from app.models.evaluation import EvaluationReport
    er = EvaluationReport(
        user_id=1,
        period_start=datetime.utcnow() - timedelta(days=7),
        period_end=datetime.utcnow(),
        summary={}, strengths=[], weaknesses=[], recommendations=[],
        next_steps=report["next_steps"],
        report_text=text,
    )
    db.add(er)
    db.commit()
    assert er.next_steps == report["next_steps"], "next_steps 应可持久化"


def test_review_line_helper():
    from app.agents.evaluation_agent import _review_line
    assert "暂无复习计划" in _review_line({})
    line = _review_line({"review": {"total": 10, "mastered": 3, "due_today": 2, "avg_retention": 0.62}})
    assert "10 个知识点" in line and "62%" in line
