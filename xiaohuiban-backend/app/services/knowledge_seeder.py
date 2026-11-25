"""
课程知识库种子数据生成器
写入知识图谱表 + 将课程讲义语料向量化存入 ChromaDB

数据源：
- 知识点元数据：app/services/course_knowledge.py（与 PathAgent 共用）
- 讲义语料：app/content/lectures/（内置图文讲义，RAG 权威语料）
"""
import asyncio
import json
import os
import sys
from pathlib import Path

# 确保项目根目录在 Python 路径中
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from app.core.database import SessionLocal, init_chroma, get_chroma_collection
from app.services.course_knowledge import COURSE_NAME, get_seeder_records, total_count


# 23 个知识点（统一数据源：app/services/course_knowledge.py）
COURSE_KNOWLEDGE_POINTS = get_seeder_records()
_KP_TOTAL = total_count()


def seed_knowledge_graph():
    """将全部知识点写入 MySQL knowledge_graph 表"""
    from app.models.knowledge_graph import KnowledgeGraphNode

    db = SessionLocal()
    try:
        # 清空已有数据
        existing = db.query(KnowledgeGraphNode).filter(KnowledgeGraphNode.course == COURSE_NAME).all()
        for node in existing:
            db.delete(node)
        db.commit()

        nodes = {}
        for i, kp in enumerate(COURSE_KNOWLEDGE_POINTS, 1):
            node = KnowledgeGraphNode(
                course=COURSE_NAME,
                name=kp["name"],
                chapter=kp["chapter"],
                difficulty=kp["difficulty"],
                prerequisites=kp["prerequisites"],   # name 列表（统一数据源）
                related=kp["related"],                # name 列表
                description=kp.get("description", f"{COURSE_NAME}核心知识点：{kp['name']}"),
            )
            db.add(node)
            db.flush()
            nodes[i] = node

        db.commit()
        print(f"[OK] 知识图谱: {len(nodes)} 个知识点已写入 MySQL")
        return nodes
    except Exception as e:
        db.rollback()
        print(f"[ERROR] 知识图谱写入失败: {e}")
        return {}
    finally:
        db.close()


async def seed_chromadb():
    """将课程讲义语料分块存入 ChromaDB（权威语料，供 RAG 事实校验检索）

    内容来自 app/content/lectures/ 的内置图文讲义，无需调用 LLM：
    启动秒级完成、离线可跑、内容与讲义页完全一致。
    """
    from app.content import LECTURES, CONTENT_VERSION

    print("[INFO] 开始灌入课程讲义语料...")

    # 初始化 ChromaDB
    init_chroma()
    collection = get_chroma_collection()
    if collection is None:
        print("[WARN] ChromaDB 不可用，跳过讲义语料灌入")
        return

    # 只清理课程自产语料，保留用户上传（user_upload）内容
    try:
        existing = collection.get(where={"source": {"$in": ["llm_generated", "course_lecture"]}})
        if existing and existing.get("ids"):
            collection.delete(ids=existing["ids"])
    except Exception:
        pass

    doc_id = 0
    covered = 0
    for kp in COURSE_KNOWLEDGE_POINTS:
        name = kp["name"]
        lec = LECTURES.get(name)
        if not lec:
            continue
        covered += 1

        chunks = split_text(lec["content"], chunk_size=300, overlap=50)
        for ci, chunk in enumerate(chunks):
            doc_id += 1
            collection.add(
                ids=[f"kp_{doc_id}"],
                documents=[chunk],
                metadatas=[{
                    "knowledge_point": name,
                    "chapter": kp["chapter"],
                    "difficulty": kp["difficulty"],
                    "chunk_index": ci,
                    "source": "course_lecture",
                }],
            )

    # 记录内容版本，供启动时判断是否需要重灌
    try:
        collection.modify(metadata={"content_version": CONTENT_VERSION})
    except Exception:
        pass

    print(f"[OK] ChromaDB: {doc_id} 个讲义文本块已存入（覆盖 {covered}/{len(COURSE_KNOWLEDGE_POINTS)} 个知识点）")


def split_text(text: str, chunk_size: int = 300, overlap: int = 50) -> list[str]:
    """简单文本分块"""
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


async def main():
    print("=" * 50)
    print("  校慧伴 知识库种子数据生成")
    print("=" * 50)

    # 1. 写入 MySQL 知识图谱
    seed_knowledge_graph()

    # 2. 生成内容并向量化
    await seed_chromadb()

    print("\n[DONE] 知识库种子数据生成完成！")


if __name__ == "__main__":
    asyncio.run(main())
