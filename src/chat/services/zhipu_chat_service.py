# -*- coding: utf-8 -*-
"""
智谱 AI（BigModel）OpenAPI v4 — OpenAI 兼容 Chat Completions。

文档根路径通常为: https://open.bigmodel.cn/api/paas/v4
实际请求: POST {base}/chat/completions
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import httpx
from PIL import Image

log = logging.getLogger(__name__)


def gemini_style_conversation_to_openai_messages(
    conversation: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """
    将 PromptService 构建的 Gemini 风格对话（role + parts）转为 OpenAI 风格 messages。
    图片等非文本部分用占位说明，便于纯文本补全模型处理。
    """
    messages: List[Dict[str, str]] = []
    for turn in conversation:
        role = turn.get("role")
        parts = turn.get("parts") or []
        if not role or not parts:
            continue
        oai_role = "user" if role == "user" else "assistant"
        chunks: List[str] = []
        for part in parts:
            if isinstance(part, str):
                if part.strip():
                    chunks.append(part)
            elif isinstance(part, Image.Image):
                chunks.append("[图片]")
            else:
                chunks.append(str(part))
        content = "\n".join(chunks).strip()
        if not content:
            continue
        messages.append({"role": oai_role, "content": content})
    return _merge_same_role_messages(messages)


def _merge_same_role_messages(
    messages: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """合并连续同 role，减少与部分 OpenAI 兼容实现的兼容性问题。"""
    if not messages:
        return []
    merged: List[Dict[str, str]] = [dict(messages[0])]
    for m in messages[1:]:
        if m["role"] == merged[-1]["role"]:
            merged[-1]["content"] = merged[-1]["content"] + "\n\n" + m["content"]
        else:
            merged.append(dict(m))
    return merged


async def zhipu_chat_completion(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: List[Dict[str, str]],
    temperature: float,
    max_tokens: int,
    thinking: Optional[Dict[str, Any]] = None,
    timeout: float = 300.0,
) -> Tuple[str, Optional[Dict[str, int]]]:
    """
    调用智谱 Chat Completions。

    thinking 与官方示例一致，例如: {"type": "enabled"}

    Returns:
        (回复文本, usage 字段解析结果或 None)
    """
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if thinking is not None:
        payload["thinking"] = thinking

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload, headers=headers)
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as e:
        body = ""
        if e.response is not None:
            body = (e.response.text or "")[:800]
        log.error("智谱 API HTTP 错误: %s 响应片段: %s", e, body)
        raise

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        log.warning("智谱 API 未返回 choices: %s", data)
        return "", None

    msg = (choices[0].get("message")) or {}
    text = (msg.get("content") or "").strip()

    usage_out: Optional[Dict[str, int]] = None
    usage = data.get("usage")
    if isinstance(usage, dict):
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        tt = usage.get("total_tokens")
        if tt is None:
            tt = pt + ct
        else:
            tt = int(tt)
        usage_out = {
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "total_tokens": tt,
        }
    return text, usage_out
