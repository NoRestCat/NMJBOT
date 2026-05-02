# -*- coding: utf-8 -*-

"""
统一 API Key 解析器

规则：
  1. 优先从数据库读取（Discord 设置 UI 配置）
  2. 回退到环境变量
  3. 日志明确标注来源

所有服务（Gemini / DeepSeek / SiliconFlow / OpenAI）共用此模块。
"""

import os
import logging
from typing import Optional, Dict

from src.chat.features.chat_settings.services.chat_settings_service import (
    chat_settings_service,
)

log = logging.getLogger(__name__)


async def resolve_api_key(
    model_id: str,
    env_key_name: str,
) -> Dict[str, str]:
    """
    解析指定模型的 API Key。

    Args:
        model_id: 模型 ID（如 "gemini-3.1-pro-preview-custom"）
        env_key_name: 环境变量名（如 "CUSTOM_GEMINI_API_KEY"）

    Returns:
        {"api_key": str, "source": "database" | "env"}
    """
    # 1. 数据库
    db_key = await chat_settings_service.get_api_key_for_model(model_id)
    if db_key:
        log.info(f"🔑 模型 '{model_id}' 使用数据库中的 API Key "
                 f"(尾4位: ...{db_key[-4:]})")
        return {"api_key": db_key, "source": "database"}

    # 2. 环境变量
    env_key = os.getenv(env_key_name, "")
    if env_key:
        log.info(f"🔑 模型 '{model_id}' 使用环境变量 ${env_key_name} "
                 f"(尾4位: ...{env_key[-4:]})")
        return {"api_key": env_key, "source": "env"}

    log.warning(f"🔑 模型 '{model_id}' 未找到 API Key（数据库和 ${env_key_name} 均未配置）")
    return {"api_key": "", "source": "none"}


async def resolve_endpoint(
    model_id: str,
    env_key_name: str,
    env_base_url_name: str,
    default_base_url: str = "",
) -> Dict[str, str]:
    """
    解析完整的端点配置（API Key + Base URL）。

    Args:
        model_id: 模型 ID
        env_key_name: API Key 环境变量名
        env_base_url_name: Base URL 环境变量名
        default_base_url: 兜底 Base URL

    Returns:
        {"api_key": str, "base_url": str, "source": "database" | "env" | "none"}
    """
    key_result = await resolve_api_key(model_id, env_key_name)
    base_url = os.getenv(env_base_url_name, default_base_url)

    return {
        "api_key": key_result["api_key"],
        "base_url": base_url.rstrip("/") if base_url else "",
        "source": key_result["source"],
    }
