"""校慧伴 后端入口"""
import sys
from pathlib import Path

# 确保项目根目录在 Python 路径中
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.database import init_db
from app.api import (auth, profile, chat, resources, path, evaluation, upload,
                     tutor, knowledge_graph, export, membership, footprint, review,
                     lectures)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时初始化数据库和 ChromaDB"""
    settings = get_settings()
    Path(settings.LOCAL_STORAGE_PATH).mkdir(parents=True, exist_ok=True)
    init_db()
    print(f"[OK] 数据库表已初始化")

    # 会员套餐与演示激活码（幂等）
    try:
        from app.core.database import SessionLocal
        from app.services.membership import ensure_plans
        _db = SessionLocal()
        try:
            ensure_plans(_db)
        finally:
            _db.close()
        print(f"[OK] 会员套餐已就绪")
    except Exception as e:
        print(f"[WARN] 会员套餐初始化失败: {e}")

    if not settings.DEEPSEEK_API_KEY:
        print(f"[WARN] DEEPSEEK_API_KEY 未配置，LLM 相关功能将不可用")

    # 初始化 ChromaDB 并注入到 RAGValidator（失败不影响主服务）
    try:
        from app.core.database import init_chroma, get_chroma_collection, SessionLocal
        from app.services.rag_validator import rag_validator
        init_chroma()
        _collection = get_chroma_collection()
        rag_validator.chroma_client = _collection
        print(f"[OK] RAG Validator 已连接 ChromaDB")

        # 自动种子化：课程切换或全新部署时按当前课程数据源灌入
        from app.services.knowledge_seeder import seed_knowledge_graph, seed_chromadb
        from app.services.course_knowledge import COURSE_NAME, total_count
        from app.models.knowledge_graph import KnowledgeGraphNode
        _seed_db = SessionLocal()
        try:
            # 旧课程（如机器学习）节点清理：课程主题切换后不残留
            _old = _seed_db.query(KnowledgeGraphNode).filter(
                KnowledgeGraphNode.course != COURSE_NAME
            ).all()
            for _n in _old:
                _seed_db.delete(_n)
            if _old:
                _seed_db.commit()
                print(f"[OK] 已清理旧课程知识图谱节点 {len(_old)} 个")
            _kg_empty = _seed_db.query(KnowledgeGraphNode).filter(
                KnowledgeGraphNode.course == COURSE_NAME
            ).count() == 0
        finally:
            _seed_db.close()
        if _kg_empty:
            seed_knowledge_graph()
            print(f"[OK] 知识图谱种子数据已写入 ({total_count()} 个知识点)")

        # 讲义语料灌入不依赖 LLM，后台异步执行避免阻塞启动
        # 触发条件：① 语料内容版本与代码不一致（讲义更新过）
        #           ② 块数 < 知识点数（上次灌入被中断的残缺库，自愈重灌；
        #              完整灌入后每个知识点产出多个分块，块数远大于知识点数，不会误触发）
        if _collection is not None:
            from app.content import CONTENT_VERSION
            _vec_count = _collection.count() if hasattr(_collection, "count") else 0
            _stored_version = ((_collection.metadata or {}).get("content_version") or "")
            if _vec_count < total_count() or _stored_version != CONTENT_VERSION:
                import asyncio as _asyncio

                async def _seed_background():
                    try:
                        await seed_chromadb()
                    except Exception as se:
                        print(f"[WARN] 后台讲义语料灌入失败: {se}")

                _asyncio.create_task(_seed_background())
                print(f"[OK] 讲义语料待更新（版本 {_stored_version or '无'} → {CONTENT_VERSION}），已在后台启动重灌")
    except Exception as e:
        print(f"[WARN] ChromaDB 初始化失败 (RAG 功能不可用): {e}")

    yield


app = FastAPI(
    title="校慧伴 API",
    description="基于多智能体的个性化高等教育学习平台",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# 注册路由
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(chat.router)
app.include_router(resources.router)
app.include_router(path.router)
app.include_router(evaluation.router)
app.include_router(upload.router)
app.include_router(tutor.router)
app.include_router(knowledge_graph.router)
app.include_router(export.router)
app.include_router(membership.router)
app.include_router(footprint.router)
app.include_router(review.router)
app.include_router(lectures.router)

# 静态文件（本地存储的资源文件）
storage_path = Path(settings.LOCAL_STORAGE_PATH)
storage_path.mkdir(parents=True, exist_ok=True)
app.mount("/api/files", StaticFiles(directory=str(storage_path)), name="files")

# 课程讲义 SVG 图解（目录挂载，路径天然限定在 diagrams 内）
from app.content import DIAGRAMS_DIR
DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/api/diagrams", StaticFiles(directory=str(DIAGRAMS_DIR)), name="diagrams")


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "xiaohuiban"}


# 允许直接 python -m app.main 启动
if __name__ == "__main__":
    import uvicorn
    print("=" * 50)
    print("  校慧伴 后端服务")
    print("  API 文档: http://localhost:8000/docs")
    print("  健康检查: http://localhost:8000/api/health")
    print("=" * 50)
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
