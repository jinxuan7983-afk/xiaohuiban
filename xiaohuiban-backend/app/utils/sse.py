"""SSE (Server-Sent Events) 工具"""
import json
from typing import AsyncGenerator


async def sse_generator(generator: AsyncGenerator[dict, None]) -> AsyncGenerator[str, None]:
    """将异步数据生成器转为 SSE 格式"""
    async for chunk in generator:
        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"


def sse_event(data: dict) -> str:
    """构造单条 SSE 消息"""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def parse_sse_event(raw: str) -> dict:
    """解析 sse_event 产生的消息为 dict（解析失败返回空 dict）

    用于编排器在转发 Agent 流式事件时提取关键字段（如分类结果、全文）。
    """
    raw = raw.strip()
    if not raw.startswith("data: "):
        return {}
    try:
        data = json.loads(raw[6:])
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, ValueError):
        return {}
