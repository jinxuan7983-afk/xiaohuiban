"""课程讲义内容资产（图文学习资料）

lectures/  23 篇 markdown 讲义（文件名 {chapter:02d}-{seq:02d}-{slug}.md，首行 `# 知识点名称` 与 course_knowledge.py 对齐）
diagrams/  SVG 图解（讲义正文中以 /api/diagrams/{file}.svg 引用，由 main.py StaticFiles 挂载）

改动讲义内容后需同步递增 CONTENT_VERSION，启动时会据此重灌 ChromaDB 语料。
"""
import re
from pathlib import Path

CONTENT_VERSION = "2026.10.1"

CONTENT_DIR = Path(__file__).resolve().parent
LECTURES_DIR = CONTENT_DIR / "lectures"
DIAGRAMS_DIR = CONTENT_DIR / "diagrams"

_FILE_RE = re.compile(r"^\d{2}-\d{2}-[a-z0-9-]+\.md$")
_DIAGRAM_RE = re.compile(r"/api/diagrams/([a-z0-9-]+\.svg)")


def _load() -> dict[str, dict]:
    lectures: dict[str, dict] = {}
    for f in sorted(LECTURES_DIR.glob("*.md")):
        if not _FILE_RE.match(f.name):
            continue
        text = f.read_text(encoding="utf-8")
        name = text.splitlines()[0].lstrip("#").strip()
        lectures[name] = {
            "slug": f.stem,
            "name": name,
            "content": text,
            "word_count": len(re.sub(r"\s", "", text)),
            "diagrams": sorted(set(_DIAGRAM_RE.findall(text))),
        }
    return lectures


# {知识点名称: 讲义}；模块导入时加载一次
LECTURES: dict[str, dict] = _load()
SLUG_TO_NAME: dict[str, str] = {v["slug"]: v["name"] for v in LECTURES.values()}


def ordered_lectures() -> list[dict]:
    """讲义元信息列表，按文件名（章节-序号）排序，与知识点体系对齐"""
    from app.services.course_knowledge import KP_BY_NAME

    out = []
    for lec in sorted(LECTURES.values(), key=lambda x: x["slug"]):
        kp = KP_BY_NAME.get(lec["name"])
        if not kp:
            continue
        out.append({
            "slug": lec["slug"],
            "name": lec["name"],
            "chapter": kp["chapter"],
            "difficulty": kp["difficulty"],
            "category": kp["category"],
            "prerequisites": kp["prerequisites"],
            "related": kp["related"],
            "description": kp["description"],
            "word_count": lec["word_count"],
            "diagram_count": len(lec["diagrams"]),
        })
    return out


def get_ordered_list() -> list[dict]:
    """带前后篇导航的讲义列表"""
    metas = ordered_lectures()
    for i, m in enumerate(metas):
        m["prev"] = metas[i - 1]["slug"] if i > 0 else None
        m["next"] = metas[i + 1]["slug"] if i < len(metas) - 1 else None
    return metas
