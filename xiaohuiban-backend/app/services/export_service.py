"""资源导出服务 — 将 AI 生成的内容导出为 Word/PPT/ZIP（赛题 P0 待办）

支持的导出格式：
- document / code → Word (.docx) — Markdown 转 docx，保留标题/列表/代码块/表格
- quiz → Word 试卷 (.docx) — 含题目页 + 答案页
- mindmap → Word 大纲 (.docx) — 树形结构缩进展示
- video → PowerPoint (.pptx) — 每场景一页幻灯片
- path → Word 时间线 (.docx) — 步骤表格 + 里程碑
- batch → ZIP 打包

依赖：python-docx, python-pptx（requirements.txt 已含）
"""
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Optional

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from pptx import Presentation
from pptx.util import Inches as PptxInches, Pt as PptxPt


# ============================================================
# 工具：解析资源 content 字段
# ============================================================

def _set_paragraph_shading(paragraph, fill_hex: str):
    """给段落添加底色（用于代码块灰底）"""
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_hex)
    pPr.append(shd)


def parse_resource_content(content: str, resource_type: str) -> dict:
    """解析 resources.content 字段，返回结构化数据

    content 可能是：
    - 纯 Markdown 字符串（document/code）
    - JSON 字符串（quiz/mindmap/video，含 type/title/... 字段）
    """
    if not content:
        return {"type": resource_type, "content": "", "title": ""}

    try:
        data = json.loads(content)
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, ValueError):
        pass

    # 纯文本/Markdown
    return {"type": resource_type, "content": content, "title": ""}


# ============================================================
# 一、Markdown → Word（document / code 资源）
# ============================================================

def markdown_to_docx(doc: Document, md_text: str):
    """将 Markdown 文本写入 docx Document

    支持的元素：ATX 标题(#~####)、无序/有序列表、代码块、引用、表格、段落、加粗/斜体。
    """
    if not md_text:
        return

    lines = md_text.split("\n")
    i = 0
    in_code_block = False
    code_buffer = []

    while i < len(lines):
        line = lines[i]

        # 代码块
        if line.strip().startswith("```"):
            if in_code_block:
                # 结束代码块：把累积的代码作为单一段落，等宽字体
                p = doc.add_paragraph()
                run = p.add_run("\n".join(code_buffer))
                run.font.name = "Consolas"
                run.font.size = Pt(10)
                # 中文字体回退
                rPr = run._element.get_or_add_rPr()
                rFonts = rPr.find(qn('w:rFonts'))
                if rFonts is None:
                    from docx.oxml import OxmlElement
                    rFonts = OxmlElement('w:rFonts')
                    rPr.append(rFonts)
                rFonts.set(qn('w:eastAsia'), 'Consolas')
                # 浅灰底色（通过段落 shading）
                _set_paragraph_shading(p, "F2F2F2")
                code_buffer = []
                in_code_block = False
            else:
                in_code_block = True
            i += 1
            continue

        if in_code_block:
            code_buffer.append(line)
            i += 1
            continue

        # 标题
        m = re.match(r'^(#{1,6})\s+(.+)$', line)
        if m:
            level = len(m.group(1))
            text = _strip_inline_md(m.group(2))
            doc.add_heading(text, level=min(level, 6))
            i += 1
            continue

        # 引用
        if line.startswith(">"):
            text = _strip_inline_md(line.lstrip(">").strip())
            p = doc.add_paragraph(text)
            p.paragraph_format.left_indent = Inches(0.5)
            for run in p.runs:
                run.italic = True
                run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
            i += 1
            continue

        # 无序列表
        if re.match(r'^\s*[-*+]\s+', line):
            text = _strip_inline_md(re.sub(r'^\s*[-*+]\s+', '', line))
            doc.add_paragraph(text, style="List Bullet")
            i += 1
            continue

        # 有序列表
        if re.match(r'^\s*\d+\.\s+', line):
            text = _strip_inline_md(re.sub(r'^\s*\d+\.\s+', '', line))
            doc.add_paragraph(text, style="List Number")
            i += 1
            continue

        # 表格（简单 GFM 表格）
        if "|" in line and i + 1 < len(lines) and re.match(r'^\s*\|[\s\-:|]+\|\s*$', lines[i + 1]):
            _add_table(doc, lines, i)
            # 跳过表格行
            i += 1
            while i < len(lines) and "|" in lines[i]:
                i += 1
            continue

        # 空行
        if not line.strip():
            i += 1
            continue

        # 普通段落
        doc.add_paragraph(_strip_inline_md(line))
        i += 1

    # 收尾未闭合的代码块
    if in_code_block and code_buffer:
        p = doc.add_paragraph()
        run = p.add_run("\n".join(code_buffer))
        run.font.name = "Consolas"
        run.font.size = Pt(10)


def _strip_inline_md(text: str) -> str:
    """去除行内 Markdown 标记（**加粗**、*斜体*、`代码`、[链接](url)）"""
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'`(.+?)`', r'\1', text)
    text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)
    return text


def _add_table(doc: Document, lines: list, start: int):
    """添加 GFM 表格"""
    header = [c.strip() for c in lines[start].strip("|").split("|")]
    rows = []
    i = start + 2
    while i < len(lines) and "|" in lines[i] and lines[i].strip():
        rows.append([c.strip() for c in lines[i].strip("|").split("|")])
        i += 1

    table = doc.add_table(rows=1 + len(rows), cols=len(header))
    table.style = "Light Grid Accent 1"
    for j, h in enumerate(header):
        table.rows[0].cells[j].text = _strip_inline_md(h)
    for ri, row in enumerate(rows, 1):
        for j, c in enumerate(row):
            if j < len(header):
                table.rows[ri].cells[j].text = _strip_inline_md(c)


def export_document_docx(title: str, content: str) -> bytes:
    """导出文档/代码资源为 Word"""
    doc = Document()
    doc.add_heading(title or "学习文档", level=0)
    markdown_to_docx(doc, content)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ============================================================
# 二、题目 → Word 试卷
# ============================================================

def export_quiz_docx(title: str, questions: list) -> bytes:
    """导出题目为 Word 试卷（含答案页）"""
    doc = Document()
    doc.add_heading(title or "练习试卷", level=0)

    # 题目部分
    doc.add_heading("一、题目", level=1)
    for i, q in enumerate(questions, 1):
        doc.add_heading(f"{i}. {q.get('question', '')}", level=2)
        options = q.get("options", [])
        if options:
            for opt in options:
                doc.add_paragraph(_strip_inline_md(str(opt)), style="List Bullet")
        qtype = q.get("type", "")
        if qtype:
            p = doc.add_paragraph()
            p.add_run(f"（题型：{qtype}）").italic = True

    # 答案部分（分页）
    doc.add_page_break()
    doc.add_heading("二、参考答案与解析", level=1)
    for i, q in enumerate(questions, 1):
        p = doc.add_paragraph()
        p.add_run(f"{i}. ").bold = True
        p.add_run(f"答案：{q.get('answer', '—')}")
        explanation = q.get("explanation", "")
        if explanation:
            doc.add_paragraph(f"解析：{_strip_inline_md(explanation)}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ============================================================
# 三、思维导图 → Word 大纲
# ============================================================

def export_mindmap_docx(title: str, tree: dict) -> bytes:
    """导出思维导图为 Word 大纲（缩进树形）"""
    doc = Document()
    doc.add_heading(title or "思维导图", level=0)

    def _render_node(node, level=1):
        if not isinstance(node, dict):
            doc.add_paragraph(str(node), style=f"Heading {min(level, 6)}")
            return
        label = node.get("title") or node.get("label") or node.get("name") or node.get("topic", "")
        if label:
            doc.add_heading(str(label), level=min(level, 6))
        children = node.get("children") or node.get("sub_nodes") or node.get("nodes") or []
        for child in children:
            _render_node(child, level + 1)

    if isinstance(tree, dict):
        _render_node(tree, level=1)
    elif isinstance(tree, list):
        for node in tree:
            _render_node(node, level=1)
    else:
        doc.add_paragraph(str(tree))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ============================================================
# 四、视频脚本 → PPT
# ============================================================

def export_video_pptx(title: str, scenes: list) -> bytes:
    """导出视频脚本为 PPT（每场景一页）"""
    prs = Presentation()
    # 16:9
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)

    # 标题页
    slide_layout = prs.slide_layouts[6]  # 空白布局
    slide = prs.slides.add_slide(slide_layout)
    box = slide.shapes.add_textbox(PptxInches(1), PptxInches(3), PptxInches(11), PptxInches(1.5))
    box.text_frame.text = title or "视频脚本"
    for p in box.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = PptxPt(40)
            r.font.bold = True

    # 每场景一页
    for i, scene in enumerate(scenes, 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])

        # 场景编号
        num_box = slide.shapes.add_textbox(PptxInches(0.5), PptxInches(0.3), PptxInches(3), PptxInches(0.6))
        num_box.text_frame.text = f"场景 {i}"
        for p in num_box.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = PptxPt(18)
                r.font.bold = True

        # 标题
        scene_title = scene.get("title") or scene.get("scene_title") or scene.get("name", "")
        if scene_title:
            title_box = slide.shapes.add_textbox(PptxInches(0.5), PptxInches(1), PptxInches(12), PptxInches(0.8))
            title_box.text_frame.text = str(scene_title)
            for p in title_box.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = PptxPt(28)
                    r.font.bold = True

        # 画面描述
        visual = scene.get("visual") or scene.get("scene_description") or scene.get("image", "")
        if visual:
            vis_box = slide.shapes.add_textbox(PptxInches(0.5), PptxInches(2), PptxInches(12), PptxInches(2))
            vis_box.text_frame.text = f"【画面】\n{visual}"
            for p in vis_box.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = PptxPt(16)

        # 解说词
        narration = scene.get("narration") or scene.get("voiceover") or scene.get("script") or scene.get("content", "")
        if narration:
            nar_box = slide.shapes.add_textbox(PptxInches(0.5), PptxInches(4.2), PptxInches(12), PptxInches(2.8))
            nar_box.text_frame.text = f"【解说】\n{narration}"
            for p in nar_box.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = PptxPt(14)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ============================================================
# 五、学习路径 → Word 时间线
# ============================================================

def export_path_docx(path_data: dict) -> bytes:
    """导出学习路径为 Word（步骤表格 + 里程碑）"""
    doc = Document()
    doc.add_heading(path_data.get("name", "学习路径"), level=0)

    desc = path_data.get("description", "")
    if desc:
        doc.add_paragraph(desc)

    # 基本信息
    p = doc.add_paragraph()
    p.add_run(f"课程：{path_data.get('course', '')}    ").bold = True
    p.add_run(f"预计总时长：{path_data.get('total_estimated_hours', '—')} 小时    ")
    p.add_run(f"目标水平：{path_data.get('target_level', '—')}")

    # 步骤表格
    steps = path_data.get("steps", []) or []
    if steps:
        doc.add_heading("学习步骤", level=1)
        table = doc.add_table(rows=1 + len(steps), cols=5)
        table.style = "Light Grid Accent 1"
        headers = ["序号", "知识点", "难度", "预计时间", "学习目标"]
        for j, h in enumerate(headers):
            table.rows[0].cells[j].text = h
        for i, step in enumerate(steps, 1):
            row = table.rows[i]
            row.cells[0].text = str(step.get("order", i))
            row.cells[1].text = str(step.get("topic", ""))
            row.cells[2].text = str(step.get("difficulty", ""))
            row.cells[3].text = str(step.get("estimated_time", ""))
            objectives = step.get("learning_objectives", []) or []
            row.cells[4].text = "；".join(str(o) for o in objectives[:2])

        # 详细说明
        doc.add_heading("步骤详情", level=1)
        for i, step in enumerate(steps, 1):
            doc.add_heading(f"步骤 {i}：{step.get('topic', '')}", level=2)
            doc.add_paragraph(f"说明：{step.get('description', '')}")
            criteria = step.get("completion_criteria", "")
            if criteria:
                p = doc.add_paragraph()
                p.add_run("完成标准：").bold = True
                p.add_run(str(criteria))

    # 里程碑
    milestones = path_data.get("milestones", []) or []
    if milestones:
        doc.add_heading("阶段里程碑", level=1)
        for m in milestones:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"{m.get('name', '')}（步骤 {m.get('at_step', '—')}）").bold = True
            doc.add_paragraph(str(m.get("description", "")))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ============================================================
# 六、批量打包 ZIP
# ============================================================

def export_batch_zip(items: list) -> bytes:
    """批量导出为 ZIP

    Args:
        items: [{"filename": str, "data": bytes}, ...]
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in items:
            zf.writestr(item["filename"], item["data"])
    return buf.getvalue()


# ============================================================
# 七、统一入口：根据资源类型自动选择导出方式
# ============================================================

def export_resource(resource_dict: dict) -> tuple[str, bytes]:
    """根据资源类型导出，返回 (filename, file_bytes)

    Args:
        resource_dict: {"type": "document|quiz|mindmap|code|video", "title": str, "content": str}
    """
    rtype = resource_dict.get("type", "")
    title = resource_dict.get("title", "学习资源")
    content_raw = resource_dict.get("content", "")
    parsed = parse_resource_content(content_raw, rtype)

    safe_title = re.sub(r'[\\/:*?"<>|]', "_", title)[:50]

    if rtype == "quiz":
        questions = parsed.get("questions", []) if isinstance(parsed, dict) else []
        return f"{safe_title}.docx", export_quiz_docx(title, questions)

    if rtype == "mindmap":
        tree = parsed.get("tree", {}) if isinstance(parsed, dict) else {}
        return f"{safe_title}.docx", export_mindmap_docx(title, tree)

    if rtype == "video":
        scenes = parsed.get("scenes", []) if isinstance(parsed, dict) else []
        return f"{safe_title}.pptx", export_video_pptx(title, scenes)

    # document / code → Word
    md_content = parsed.get("content", content_raw) if isinstance(parsed, dict) else content_raw
    return f"{safe_title}.docx", export_document_docx(title, md_content)
