# -*- coding: utf-8 -*-
"""
智谱 AI（BigModel）GLM 调用参数集中配置。

对应官方示例::
    POST {base}/chat/completions
    Authorization: Bearer <api_key>
    body: model, messages, thinking, max_tokens, temperature ...

环境变量见项目根目录 ``.env.example`` 中 ``ZHIPU_*`` 段。
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

# 通用 API 根（不含 /chat/completions）
API_BASE_URL = os.getenv(
    "ZHIPU_API_BASE_URL", "https://open.bigmodel.cn/api/paas/v4"
).rstrip("/")

# 控制台创建的 API Key
API_KEY = (os.getenv("ZHIPU_API_KEY") or "").strip()

# 与智谱开放平台文档中的模型 id 一致，例如 glm-5
MODEL_NAME = os.getenv("ZHIPU_MODEL_NAME", "glm-5")


def _bool_env(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


# 与官方 curl 示例对齐的默认生成参数
TEMPERATURE = float(os.getenv("ZHIPU_TEMPERATURE", "1.0"))
MAX_TOKENS = int(os.getenv("ZHIPU_MAX_TOKENS", "65536"))
REQUEST_TIMEOUT = float(os.getenv("ZHIPU_REQUEST_TIMEOUT", "300"))

GENERATION_CONFIG = {
    "temperature": TEMPERATURE,
    "max_tokens": MAX_TOKENS,
}


# 与 Discord「更换AI模型」、src.config.AVAILABLE_AI_MODELS 中的 id 一致（小写 glm-5）
ZHIPU_UI_MODEL_IDS = frozenset({"glm-5", "glm-5.1"})


def normalize_ui_model_id(name: Optional[str]) -> str:
    """
    规范化用户/数据库中的模型 id，避免 ``glm-5 ``、全角连字符等导致
    无法命中智谱分支，从而误把 ``glm-5`` 传给 Google Gemini API（404）。

    同时去掉 ``models/`` 前缀（与 SDK 内部 ``models/glm-5`` 形式对齐）。
    """
    if name is None:
        return ""
    s = str(name).strip()
    for ch in ("－", "﹣", "–", "—", "‑"):
        s = s.replace(ch, "-")
    if s.startswith("models/"):
        s = s[len("models/") :]
    return s


def is_zhipu_ui_model(name: Optional[str]) -> bool:
    """当前是否应选择智谱 OpenAPI（/chat/completions），而非 Gemini。"""
    s = normalize_ui_model_id(name)
    if not s:
        return False
    return s.lower() in {m.lower() for m in ZHIPU_UI_MODEL_IDS}


def get_thinking_payload() -> Optional[Dict[str, Any]]:
    """
    与官方示例一致，请求体中增加::

        "thinking": {"type": "enabled"}

    关闭思考链：环境变量 ``ZHIPU_THINKING_ENABLED=false``
    """
    if not _bool_env("ZHIPU_THINKING_ENABLED", True):
        return None
    thinking_type = os.getenv("ZHIPU_THINKING_TYPE", "enabled").strip()
    return {"type": thinking_type}
