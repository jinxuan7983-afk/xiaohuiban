"""长期记忆服务 — 储存记忆 + 按需提取 + 渐进式披露

设计要点：
- 储存：tutor 对话结束后由 LLM 提取"值得长期记住"的条目，按 (user, key, type) 去重合并；
  LLM 不可用时降级为"知识点 + 问答摘要"直接入库（保证离线/测试可用）
- 按需提取：每轮对话开始时，用当前问题做混合检索
  （ChromaDB 语义相似 + 关键词命中 + 时间衰减/重要度加权），取 top-k
- 渐进式披露：检索默认只给 L1 摘要；与问题强相关的记忆才带 L3 全文，
  避免上下文膨胀，也符合"记忆按需逐层展开"的产品理念
- 记忆同时写入 Chroma user_memories collection（向量）与 SQLite（结构化字段）
"""
import math
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.memory import MemoryItem
from app.services.membership import is_member, FREE_LIMITS

# 检索配置
RETRIEVE_TOP_K = 5
# 相关度阈值：超过则注入 L3 全文（渐进式披露的"展开"条件）
STRONG_RELEVANCE = 0.75

MEMORY_EXTRACT_PROMPT = """你是一个记忆管理器。从下面这轮师生对话中提取值得长期记住的信息，用于后续个性化辅导。课程是《计算机网络》。

提取类型：
- knowledge: 学生学到的核心知识点
- mistake: 学生暴露的易错点/薄弱点
- fact: 关于学生本人的事实（专业、目标、水平等）
- preference: 学生的学习偏好

只返回 JSON 数组（不要其他文字），每项格式：
{"type": "knowledge", "key": "主题（20字内）", "summary": "一句话摘要（60字内）", "content": "完整内容（200字内）", "keywords": ["关键词"], "importance": 3}
importance 取 1-5。最多 3 条，没有值得记的就返回 []

学生提问：{question}
老师回答（节选）：{answer}"""

# 中文停用词（检索分词用，够用即可）
_STOPWORDS = {"的", "了", "是", "什么", "怎么", "为什么", "如何", "和", "与", "在", "有", "对", "中", "我", "你", "他", "请", "吗", "呢", "吧", "一下", "这个", "那个", "哪些", "区别", "关系"}


def _tokenize(text: str) -> set[str]:
    """简易中文分词：按 2-gram + 单字关键词切分（无外部分词依赖）"""
    text = (text or "").strip()
    if not text:
        return set()
    tokens = set()
    # 连续的英文/数字词
    buf = ""
    for ch in text:
        if ch.isascii() and (ch.isalnum()):
            buf += ch.lower()
        else:
            if len(buf) >= 2:
                tokens.add(buf)
            buf = ""
    if len(buf) >= 2:
        tokens.add(buf)
    # 中文 2-gram
    cleaned = "".join(ch for ch in text if not (ch.isascii() and ch.isalnum()))
    for i in range(len(cleaned) - 1):
        gram = cleaned[i:i + 2]
        if gram not in _STOPWORDS:
            tokens.add(gram)
    return tokens


# ---- ChromaDB 用户记忆向量库 ----

_memory_collection = None


def init_memory_collection():
    """初始化（或获取）user_memories 向量 collection，失败返回 None（检索自动降级关键词）"""
    global _memory_collection
    if _memory_collection is not None:
        return _memory_collection
    try:
        from app.core.database import _chroma_client
        if _chroma_client is None:
            return None
        _memory_collection = _chroma_client.get_or_create_collection(
            name="user_memories",
            metadata={"description": "User long-term memories for xiaohuiban"},
        )
        return _memory_collection
    except Exception as e:
        print(f"[Memory] Chroma user_memories 初始化失败（降级关键词检索）: {e}")
        return None


def _chroma_search(user_id: int, query: str, k: int) -> dict[int, float]:
    """语义检索：{memory_id: 相似度 0~1}，失败返回空 dict"""
    coll = init_memory_collection()
    if coll is None or not query:
        return {}
    try:
        res = coll.query(
            query_texts=[query],
            n_results=min(k * 2, 20),
            where={"user_id": user_id},
        )
        scores = {}
        ids = (res.get("ids") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        for mid, dist in zip(ids, dists):
            try:
                scores[int(mid.replace("mem_", ""))] = max(0.0, 1.0 - float(dist))
            except (ValueError, AttributeError):
                continue
        return scores
    except Exception:
        return {}


# ---- 储存 ----

async def extract_and_save(
    db: Session, user_id: int, session_id: str,
    question: str, answer: str, knowledge_points: list[str] | None = None,
) -> list[MemoryItem]:
    """从一轮对话提取记忆并入库（LLM 提取，失败降级为知识点直存）

    返回本次新存/更新的记忆列表。
    """
    items = await _extract_with_llm(question, answer)
    if items is None:
        # 降级：LLM 不可用 → 每个知识点存一条 knowledge 记忆
        items = [
            {
                "type": "knowledge",
                "key": kp,
                "summary": f"学过「{kp}」：{question[:50]}",
                "content": answer[:800],
                "keywords": list(_tokenize(question))[:8],
                "importance": 3,
            }
            for kp in (knowledge_points or [])[:3]
        ]

    saved = []
    for it in items:
        if not it.get("key"):
            continue
        mem = save_memory(
            db, user_id=user_id, session_id=session_id,
            memory_type=it.get("type", "knowledge"),
            key=it["key"], summary=it.get("summary", ""),
            content=it.get("content", ""), keywords=it.get("keywords", []),
            importance=int(it.get("importance", 3)),
        )
        if mem:
            saved.append(mem)
    return saved


async def _extract_with_llm(question: str, answer: str) -> list[dict] | None:
    """LLM 提取记忆条目，异常返回 None（调用方降级）"""
    from app.services.llm import deepseek_llm
    import json as _json
    try:
        raw = await deepseek_llm.chat(
            [{"role": "user", "content": MEMORY_EXTRACT_PROMPT.format(question=question[:500], answer=answer[:1200])}],
            temperature=0.2,
            max_tokens=600,
        )
        start, end = raw.find("["), raw.rfind("]") + 1
        if start < 0 or end <= start:
            return None
        data = _json.loads(raw[start:end])
        return data if isinstance(data, list) else None
    except Exception:
        return None


def save_memory(
    db: Session, user_id: int, session_id: str, memory_type: str,
    key: str, summary: str, content: str, keywords: list, importance: int,
) -> MemoryItem | None:
    """入库（同 user+type+key 去重合并）+ 同步 Chroma 向量"""
    key = (key or "").strip()
    if not key:
        return None

    mem = (
        db.query(MemoryItem)
        .filter(
            MemoryItem.user_id == user_id,
            MemoryItem.memory_type == memory_type,
            MemoryItem.key == key,
        )
        .first()
    )
    if mem:
        # 合并：内容更新、重要度取高、关键词并集
        mem.summary = summary or mem.summary
        if content and len(content) >= len(mem.content or ""):
            mem.content = content
        old_kw = set(mem.keywords or [])
        mem.keywords = sorted(old_kw | set(keywords or []))[:16]
        mem.importance = max(mem.importance or 1, importance)
        mem.status = "active"
        mem.source_session = session_id
        mem.updated_at = datetime.utcnow()
    else:
        mem = MemoryItem(
            user_id=user_id,
            memory_type=memory_type,
            key=key,
            summary=summary or key,
            content=content or "",
            keywords=keywords or [],
            importance=max(1, min(5, importance)),
            source_session=session_id,
        )
        db.add(mem)
    db.commit()
    _enforce_memory_limit(db, user_id)
    _upsert_chroma(mem)
    return mem


def _enforce_memory_limit(db: Session, user_id: int):
    """免费用户记忆容量限制：超出后按 LRU 归档最旧的记忆（不删数据，会员/升级后可见）

    会员不限容量。"会员 = 更大的大脑容量"权益的实现点。
    """
    limit = 9999 if is_member(_load_user(db, user_id)) else FREE_LIMITS["memory_limit"]
    active_count = (
        db.query(MemoryItem)
        .filter(MemoryItem.user_id == user_id, MemoryItem.status == "active")
        .count()
    )
    if active_count <= limit:
        return
    overflow = active_count - limit
    oldest = (
        db.query(MemoryItem)
        .filter(MemoryItem.user_id == user_id, MemoryItem.status == "active")
        .order_by(MemoryItem.updated_at.asc())
        .limit(overflow)
        .all()
    )
    for mem in oldest:
        mem.status = "archived"
    db.commit()
    if oldest:
        print(f"[Memory] 免费版记忆容量已满（{limit} 条），已归档最旧 {len(oldest)} 条")


def _load_user(db: Session, user_id: int):
    from app.models.user import User
    return db.query(User).filter(User.id == user_id).first()


def _upsert_chroma(mem: MemoryItem):
    """把记忆向量化写入 Chroma（失败静默，检索走关键词降级）"""
    coll = init_memory_collection()
    if coll is None:
        return
    try:
        text = f"{mem.key}。{mem.summary}。{mem.content}"
        coll.upsert(
            ids=[f"mem_{mem.id}"],
            documents=[text[:2000]],
            metadatas=[{"user_id": mem.user_id, "memory_type": mem.memory_type, "key": mem.key}],
        )
    except Exception as e:
        print(f"[Memory] 向量写入失败（不影响记忆入库）: {e}")


# ---- 按需提取 ----

def retrieve_memories(
    db: Session, user_id: int, query: str, k: int = RETRIEVE_TOP_K,
) -> list[tuple[MemoryItem, float]]:
    """混合检索最相关的 k 条记忆：[(MemoryItem, 相关度 0~1)]

    相关度 = 0.55×语义 + 0.45×关键词 + 重要度/时间加成
    """
    memories = (
        db.query(MemoryItem)
        .filter(MemoryItem.user_id == user_id, MemoryItem.status == "active")
        .order_by(MemoryItem.updated_at.desc())
        .limit(200)
        .all()
    )
    if not memories:
        return []

    query_tokens = _tokenize(query)
    semantic = _chroma_search(user_id, query, k)
    now = datetime.utcnow()

    scored = []
    for mem in memories:
        # 关键词分：查询 token 命中 key/summary/keywords 的比例
        key_tokens = _tokenize(f"{mem.key} {' '.join(mem.keywords or [])}") or _tokenize(mem.key)
        if query_tokens and key_tokens:
            overlap = len(query_tokens & key_tokens)
            kw_score = min(1.0, overlap / max(1, min(len(query_tokens), 4)))
        else:
            kw_score = 0.0
        sem_score = semantic.get(mem.id, 0.0)

        # 加成：重要度（0~0.15）+ 近期使用（0~0.1）
        imp_bonus = (mem.importance or 3) / 5 * 0.15
        days = max(0.0, (now - (mem.last_accessed_at or mem.created_at or now)).total_seconds() / 86400)
        recency_bonus = math.exp(-days / 30) * 0.1

        score = min(1.0, 0.55 * sem_score + 0.45 * kw_score + imp_bonus + recency_bonus)
        if score > 0.08:
            scored.append((mem, round(score, 4)))

    scored.sort(key=lambda x: x[1], reverse=True)
    top = scored[:k]

    # 按需提取统计
    for mem, _ in top:
        mem.access_count = (mem.access_count or 0) + 1
        mem.last_accessed_at = now
    db.commit()
    return top


def build_memory_context(scored: list[tuple[MemoryItem, float]]) -> str:
    """把检索到的记忆渲染为注入 prompt 的上下文块（渐进式披露）

    - 默认只注入 L1 一句话摘要
    - 相关度 >= STRONG_RELEVANCE 的记忆展开 L3 完整内容
    """
    if not scored:
        return ""
    lines = ["## 长期记忆（从该学生的历史学习记忆中按需提取，讲解时可自然关联，不必逐条念出）"]
    for mem, score in scored:
        tag = {"knowledge": "已学", "mistake": "易错", "fact": "情况", "preference": "偏好"}.get(mem.memory_type, "记忆")
        if score >= STRONG_RELEVANCE and mem.content:
            lines.append(f"- [展开]（{tag}·相关度{score:.2f}）{mem.key}：{mem.summary}\n  详情：{mem.content[:400]}")
        else:
            lines.append(f"- [摘要]（{tag}·相关度{score:.2f}）{mem.key}：{mem.summary}")
    return "\n".join(lines)


def serialize_memory(mem: MemoryItem, full: bool = False) -> dict:
    """API 序列化；full=False 时只给 L1/L2（渐进式披露）"""
    data = {
        "id": mem.id,
        "memory_type": mem.memory_type,
        "key": mem.key,
        "summary": mem.summary,
        "keywords": mem.keywords or [],
        "importance": mem.importance,
        "access_count": mem.access_count,
        "status": mem.status,
        "created_at": mem.created_at.isoformat() if mem.created_at else None,
    }
    if full:
        data["content"] = mem.content
    return data
