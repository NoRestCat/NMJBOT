# -*- coding: utf-8 -*-

"""
模型路由分发器
根据模型名称将请求路由到相应的 AI 服务。
所有模型类型判断均从 model_registry 驱动，避免硬编码。
"""

import logging
from typing import Optional
from src.chat.config.model_registry import get_model_provider

log = logging.getLogger(__name__)


class ModelRouter:
    """模型路由分发器 — 全部逻辑由 MODEL_REGISTRY 的 provider 字段驱动"""

    @staticmethod
    def get_model_type(model_name: Optional[str]) -> str:
        """
        获取模型的路由类型。

        Returns:
            "deepseek" / "siliconflow" / "zhipu" / "gemini" / "openai_compatible"
        """
        if not model_name:
            return "gemini"
        return get_model_provider(model_name.strip())


# 单例实例
model_router = ModelRouter()
