"""v3.3 课程讲义测试

覆盖：23 篇讲义内容完整性（覆盖全部知识点 + 字数下限）、SVG 图解引用与文件一致、
lectures API（列表/详情/404/学习足迹）、复习计划纳入幂等、视频类型移除回归、
diagrams 静态端点与目录穿越防护。
"""
import sys
import uuid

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


def _make_user(db):
    from app.models.user import User
    from app.utils.auth import create_access_token

    u = User(username=f"lec_{uuid.uuid4().hex[:10]}", password_hash="x")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u, {"Authorization": f"Bearer {create_access_token(u.id)}"}


# ---------- 内容完整性 ----------

def test_lectures_cover_all_knowledge_points():
    from app.content import LECTURES
    from app.services.course_knowledge import get_knowledge_point_names

    missing = [n for n in get_knowledge_point_names() if n not in LECTURES]
    assert not missing, f"缺少讲义的知识点: {missing}"
    assert len(LECTURES) == 23


def test_lecture_length_floor():
    """每篇讲义至少 800 字（去空白），保证资料密度"""
    from app.content import LECTURES

    thin = {k: v["word_count"] for k, v in LECTURES.items() if v["word_count"] < 800}
    assert not thin, f"字数不足 800 的讲义: {thin}"


def test_lecture_diagram_refs_exist():
    """讲义中引用的 SVG 必须真实存在；图解文件都应被引用（防孤儿文件）"""
    from app.content import LECTURES, DIAGRAMS_DIR

    files = {p.name for p in DIAGRAMS_DIR.glob("*.svg")}
    referenced = set()
    for lec in LECTURES.values():
        referenced |= set(lec["diagrams"])
    missing = referenced - files
    assert not missing, f"引用但缺失的图解: {missing}"
    orphan = files - referenced
    assert not orphan, f"存在但未被引用的图解: {orphan}"


def test_lecture_slugs_ordered_and_linked():
    """列表按章节顺序排布，prev/next 链完整成环状前后衔接"""
    from app.content import get_ordered_list

    metas = get_ordered_list()
    slugs = [m["slug"] for m in metas]
    assert slugs == sorted(slugs)
    chapters = [m["chapter"] for m in metas]
    assert chapters == sorted(chapters)
    for i, m in enumerate(metas):
        assert m["prev"] == (slugs[i - 1] if i > 0 else None)
        assert m["next"] == (slugs[i + 1] if i < len(slugs) - 1 else None)


# ---------- lectures API ----------

def test_lectures_list_api(app_client, db):
    user, headers = _make_user(db)
    r = app_client.get("/api/lectures", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 23
    first = data[0]
    for key in ("slug", "name", "chapter", "difficulty", "category",
                "prerequisites", "related", "description", "word_count", "diagram_count"):
        assert key in first
    assert "content" not in first, "列表不应携带正文"
    assert first["prev"] is None and first["next"]


def test_lecture_detail_api_and_view_record(app_client, db):
    from app.models.learning_record import LearningRecord

    user, headers = _make_user(db)
    slug = "05-02-tcp-connection"
    r = app_client.get(f"/api/lectures/{slug}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "TCP 连接管理"
    assert data["content"].startswith("# ")
    assert "api/diagrams/tcp-handshake-teardown.svg" in data["content"]
    assert data["prev"] and data["next"]

    rec = (
        db.query(LearningRecord)
        .filter(LearningRecord.user_id == user.id, LearningRecord.action == "view")
        .order_by(LearningRecord.id.desc())
        .first()
    )
    assert rec is not None
    assert rec.knowledge_point == "TCP 连接管理"
    assert rec.detail.get("source") == "lecture"


def test_lecture_detail_404(app_client, db):
    _, headers = _make_user(db)
    r = app_client.get("/api/lectures/no-such-lecture", headers=headers)
    assert r.status_code == 404


def test_mark_learned_writes_complete_record(app_client, db):
    from app.models.learning_record import LearningRecord

    user, headers = _make_user(db)
    r = app_client.post("/api/lectures/01-02-performance-metrics/mark-learned", headers=headers)
    assert r.status_code == 200
    assert r.json()["knowledge_point"] == "网络性能指标"

    rec = (
        db.query(LearningRecord)
        .filter(LearningRecord.user_id == user.id, LearningRecord.action == "complete")
        .order_by(LearningRecord.id.desc())
        .first()
    )
    assert rec is not None and rec.knowledge_point == "网络性能指标"


def test_mark_learned_404(app_client, db):
    _, headers = _make_user(db)
    r = app_client.post("/api/lectures/whatever/mark-learned", headers=headers)
    assert r.status_code == 404


# ---------- 复习计划纳入 ----------

def test_review_schedule_endpoint_idempotent(app_client, db):
    from app.models.review import ReviewSchedule

    user, headers = _make_user(db)
    kp = "TCP 拥塞控制"
    r1 = app_client.post("/api/review/schedule", json={"knowledge_point": kp}, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["knowledge_point"] == kp

    r2 = app_client.post("/api/review/schedule", json={"knowledge_point": kp}, headers=headers)
    assert r2.status_code == 200

    rows = (
        db.query(ReviewSchedule)
        .filter(ReviewSchedule.user_id == user.id, ReviewSchedule.knowledge_point == kp)
        .all()
    )
    assert len(rows) == 1, "重复纳入不应创建第二条计划"
    assert rows[0].source == "manual"


def test_review_schedule_unknown_kp_404(app_client, db):
    _, headers = _make_user(db)
    r = app_client.post("/api/review/schedule", json={"knowledge_point": "不存在的知识点"}, headers=headers)
    assert r.status_code == 404


# ---------- 视频类型移除回归 ----------

def test_determine_resource_types_never_video():
    from app.agents.orchestrator import orchestrator

    for msg in ("帮我生成一个视频动画讲解 TCP", "生成视频脚本", "随便来点资料"):
        types = orchestrator._determine_resource_types(msg)
        assert "video" not in types, f"消息「{msg}」仍会触发视频生成: {types}"


def test_resources_list_excludes_legacy_video(app_client, db):
    """历史遗留的 video 记录不得出现在资源列表（枚举值保留仅为兼容存量行）"""
    from app.models.resource import Resource, ResourceType, ResourceStatus

    user, headers = _make_user(db)
    db.add(Resource(
        user_id=user.id, type=ResourceType.VIDEO, status=ResourceStatus.COMPLETED,
        title="遗留视频", content="{}",
    ))
    db.add(Resource(
        user_id=user.id, type=ResourceType.QUIZ, status=ResourceStatus.COMPLETED,
        title="正常题目", content="{}",
    ))
    db.commit()

    r = app_client.get("/api/resources", headers=headers)
    assert r.status_code == 200
    items = r.json()
    types = {i["type"] for i in items}
    assert "video" not in types
    assert "quiz" in types


# ---------- diagrams 静态端点 ----------

def test_diagram_endpoint_serves_svg(app_client):
    r = app_client.get("/api/diagrams/tcp-header.svg")
    assert r.status_code == 200
    assert "image/svg" in r.headers.get("content-type", "")
    assert b"<svg" in r.content


def test_diagram_endpoint_blocks_traversal(app_client):
    # 目录穿越（..%2F 编码与明文两种形态）都必须被拒绝
    for path in ("/api/diagrams/..%2F..%2Fmain.py", "/api/diagrams/../main.py"):
        r = app_client.get(path)
        assert r.status_code in (404, 400), f"{path} 未被拦截: {r.status_code}"
