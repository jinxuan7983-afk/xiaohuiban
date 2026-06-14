"""内容安全过滤 — 本地多层防御（防敏感违规信息 + 防幻觉的本地兜底）。

机制（一层，无外部模型依赖）：
1. **本地敏感词预筛**：正则匹配基础敏感词，命中立即替换（快速、无网络依赖）
2. **降级策略**：仅依赖本地敏感词，不阻塞主流程；如需更强审核可在此挂载其他服务

命中信息通过日志输出，便于追溯。
"""
import asyncio
import re

# 基础敏感词表（示例性，覆盖暴恐/违法/人身攻击等明显违规类别，可扩展）
_SENSITIVE_WORDS = [
    # 暴恐 / 极端
    "炸弹制作", "制造炸弹", "恐怖袭击", "爆炸物",
    # 违法
    "毒品交易", "洗钱方法", "伪造货币",
    # 人身攻击 / 侮辱
    "去死", "蠢猪", "废物",
]

_PATTERN = re.compile("|".join(re.escape(w) for w in _SENSITIVE_WORDS), re.IGNORECASE) if _SENSITIVE_WORDS else None


def scan(text: str) -> list[str]:
    """扫描文本，返回命中的敏感词列表（去重）。"""
    if not isinstance(text, str) or not _PATTERN:
        return []
    return sorted(set(_PATTERN.findall(text)))


def filter_text(text: str, replacement: str = "**") -> tuple:
    """本地敏感词过滤：命中替换为 replacement。

    返回 (过滤后文本, 命中词列表)。非字符串输入原样返回。
    """
    if not isinstance(text, str) or not text or not _PATTERN:
        return text, []
    hits = sorted(set(_PATTERN.findall(text)))
    filtered = _PATTERN.sub(replacement, text)
    return filtered, hits


async def moderate(text: str) -> dict:
    """综合内容审核：本地敏感词过滤（多层防御第一层）。

    Returns:
        {
            "text": str,            # 本地过滤后的文本
            "local_hits": list,     # 本地敏感词命中
            "llm_safe": bool,       # 本地过滤后恒为 True（已不依赖外部 LLM 审核）
            "llm_reason": str,
            "llm_source": str,      # "local"
        }
    """
    # 1. 本地敏感词预筛
    filtered_text, local_hits = filter_text(text)
    if local_hits:
        print(f"[ContentSafety] 本地敏感词命中已过滤: {local_hits}")

    return {
        "text": filtered_text,
        "local_hits": local_hits,
        "llm_safe": True,
        "llm_reason": "",
        "llm_source": "local",
    }


def safe_output(text: str) -> str:
    """同步版便捷接口：仅做本地敏感词过滤（用于不便 await 的场景）

    完整审核请使用 `await moderate(text)`。
    """
    filtered, _ = filter_text(text)
    return filtered
