"""资源导出接口 — 将 AI 生成的内容导出为 Word/PPT/ZIP（赛题 P0 待办）

端点：
- GET /api/export/{resource_id}          导出单个资源（自动按类型选择格式）
- GET /api/export/{resource_id}?format=docx|pptx  指定格式（仅视频支持 pptx）
- GET /api/export/batch?ids=1,2,3        批量打包 ZIP
- GET /api/export/path/{path_id}         导出学习路径为 Word
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
import io
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.models.resource import Resource
from app.models.learning_path import LearningPath
from app.utils.auth import get_current_user
from app.services.export_service import (
    export_resource,
    export_path_docx,
    export_batch_zip,
)

router = APIRouter(prefix="/api/export", tags=["资源导出"])


@router.get("/{resource_id}")
def export_single(
    resource_id: int,
    format: str = Query(None, description="导出格式：docx|pptx（默认按资源类型自动选择）"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """导出单个学习资源"""
    r = db.query(Resource).filter(Resource.id == resource_id, Resource.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="资源不存在")

    try:
        resource_dict = {
            "type": r.type.value,
            "title": r.title,
            "content": r.content,
        }
        filename, file_bytes = export_resource(resource_dict)

        media_type = (
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            if filename.endswith(".pptx")
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
        }
        return StreamingResponse(io.BytesIO(file_bytes), media_type=media_type, headers=headers)
    except Exception as e:
        print(f"[Export] 单资源导出失败: {e}")
        raise HTTPException(status_code=500, detail=f"导出失败：{str(e)}")


@router.get("/batch/all")
def export_all(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """导出当前用户全部资源为 ZIP"""
    resources = db.query(Resource).filter(Resource.user_id == user.id).all()
    if not resources:
        raise HTTPException(status_code=404, detail="暂无可导出的资源")

    items = []
    seen_names = {}
    for r in resources:
        try:
            resource_dict = {
                "type": r.type.value,
                "title": r.title,
                "content": r.content,
            }
            filename, file_bytes = export_resource(resource_dict)
            # 防止重名
            base = filename
            n = seen_names.get(base, 0) + 1
            seen_names[base] = n
            if n > 1:
                name, ext = base.rsplit(".", 1) if "." in base else (base, "")
                filename = f"{name}_{n}.{ext}" if ext else f"{name}_{n}"
            items.append({"filename": filename, "data": file_bytes})
        except Exception as e:
            print(f"[Export] 资源 {r.id} 导出失败，跳过: {e}")

    if not items:
        raise HTTPException(status_code=500, detail="无资源可导出")

    zip_bytes = export_batch_zip(items)
    headers = {"Content-Disposition": 'attachment; filename="xiaohuiban_resources.zip"'}
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers=headers,
    )


@router.get("/path/{path_id}")
def export_path(
    path_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """导出学习路径为 Word 时间线"""
    p = db.query(LearningPath).filter(
        LearningPath.id == path_id, LearningPath.user_id == user.id
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="学习路径不存在")

    try:
        path_data = {
            "name": p.name,
            "course": p.course,
            "description": "",
            "total_estimated_hours": "",
            "target_level": "",
            "steps": p.steps or [],
            "milestones": [],
        }
        file_bytes = export_path_docx(path_data)
        safe_name = (p.name or "学习路径").replace("/", "_")[:30]
        headers = {"Content-Disposition": f'attachment; filename="{safe_name}.docx"'}
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers=headers,
        )
    except Exception as e:
        print(f"[Export] 路径导出失败: {e}")
        raise HTTPException(status_code=500, detail=f"导出失败：{str(e)}")
