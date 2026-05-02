# -*- coding: utf-8 -*-

"""
硅基流动 GLM-5 服务类
支持通过硅基流动 API 调用 GLM-5 模型
"""

import os
import logging
import httpx
from typing import Optional, Dict, List, Any
from datetime import datetime

from src.chat.config import chat_config as app_config
from src.chat.features.chat_settings.services.chat_settings_service import (
    chat_settings_service,
)

log = logging.getLogger(__name__)


class SiliconFlowService:
    """硅基流动 GLM-5 服务类，使用 OpenAI 兼容 API"""

    def __init__(self):
        self.default_api_base_url = app_config.SILICONFLOW_API_BASE_URL
        self.default_api_key = app_config.SILICONFLOW_API_KEY
        self.timeout = app_config.SILICONFLOW_REQUEST_TIMEOUT

    async def _get_endpoint_config(self, model: str) -> Dict[str, str]:
        """
        获取指定模型的端点配置。
        数据库优先 → 自定义端点 → 环境变量默认。
        """
        from src.chat.services.key_resolver import resolve_endpoint
        ep = await resolve_endpoint(
            model, "SILICONFLOW_API_KEY", "SILICONFLOW_API_BASE_URL",
            default_base_url=self.default_api_base_url,
        )
        if ep["api_key"]:
            return ep

        custom = app_config.CUSTOM_SILICONFLOW_ENDPOINTS.get(model, {})
        if custom.get("base_url") and custom.get("api_key"):
            return {"base_url": custom["base_url"], "api_key": custom["api_key"], "source": "custom_env"}

        return {"base_url": self.default_api_base_url, "api_key": "", "source": "none"}

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        model: str = "glm-5-siliconflow",
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        调用硅基流动 API 生成回复。

        Args:
            messages: 对话消息列表，格式为 [{"role": "user", "content": "..."}]
            model: 模型名称，默认为 "glm-5-siliconflow"
            temperature: 温度参数，控制随机性
            max_tokens: 最大生成 token 数
            stream: 是否使用流式输出
            **kwargs: 其他参数

        Returns:
            API 响应的 JSON 数据

        Raises:
            ValueError: 当 API Key 未配置时
            httpx.HTTPError: 当 API 请求失败时
        """
        endpoint_config = await self._get_endpoint_config(model)
        api_key = endpoint_config["api_key"]
        base_url = endpoint_config["base_url"]

        if not api_key:
            raise ValueError(
                f"模型 '{model}' 未配置 API Key。"
                "请在 Discord 设置中配置 API Key，或设置环境变量 SILICONFLOW_API_KEY。"
            )

        # 获取模型配置
        model_config = app_config.SILICONFLOW_MODELS.get(model, {})
        if max_tokens is None:
            max_tokens = model_config.get("max_tokens", 4096)

        # 获取实际的模型名称（用于 API 请求）
        actual_model_name = model_config.get("model_name", "Pro/zai-org/GLM-5")

        # 构建请求
        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        payload = {
            "model": actual_model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        # 添加额外参数
        payload.update(kwargs)

        log.info(f"调用硅基流动 API: model={model}, actual_model={actual_model_name}, messages_count={len(messages)}, base_url={base_url}")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as e:
            log.error(f"硅基流动 API 请求失败: {e.response.status_code} - {e.response.text}")
            raise
        except httpx.RequestError as e:
            log.error(f"硅基流动 API 请求错误: {e}")
            raise

    async def generate_response_stream(
        self,
        messages: List[Dict[str, str]],
        model: str = "glm-5-siliconflow",
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        **kwargs,
    ):
        """
        调用硅基流动 API 生成流式回复。

        Args:
            messages: 对话消息列表
            model: 模型名称
            temperature: 温度参数
            max_tokens: 最大生成 token 数
            **kwargs: 其他参数

        Yields:
            流式响应的每个 chunk
        """
        endpoint_config = await self._get_endpoint_config(model)
        api_key = endpoint_config["api_key"]
        base_url = endpoint_config["base_url"]

        if not api_key:
            raise ValueError(
                f"模型 '{model}' 未配置 API Key。"
                "请在 Discord 设置中配置 API Key，或设置环境变量 SILICONFLOW_API_KEY。"
            )

        # 获取模型配置
        model_config = app_config.SILICONFLOW_MODELS.get(model, {})
        if max_tokens is None:
            max_tokens = model_config.get("max_tokens", 4096)

        # 获取实际的模型名称（用于 API 请求）
        actual_model_name = model_config.get("model_name", "Pro/zai-org/GLM-5")

        # 构建请求
        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        payload = {
            "model": actual_model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        # 添加额外参数
        payload.update(kwargs)

        log.info(f"调用硅基流动 API (流式): model={model}, actual_model={actual_model_name}, messages_count={len(messages)}")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]
                            if data == "[DONE]":
                                break
                            try:
                                import json
                                yield json.loads(data)
                            except json.JSONDecodeError:
                                log.warning(f"无法解析流式响应: {data}")
                                continue
        except httpx.HTTPStatusError as e:
            log.error(f"硅基流动 API 请求失败: {e.response.status_code} - {e.response.text}")
            raise
        except httpx.RequestError as e:
            log.error(f"硅基流动 API 请求错误: {e}")
            raise


# 单例实例
siliconflow_service = SiliconFlowService()
