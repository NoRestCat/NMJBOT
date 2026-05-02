# -*- coding: utf-8 -*-

"""
DeepSeek AI 服务类
支持 DeepSeek-V4 Flash (非思考) 和 DeepSeek-V4 Pro (思考模式)，旧模型名已保留兼容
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


class DeepSeekService:
    """DeepSeek AI 服务类，使用 OpenAI 兼容 API"""

    def __init__(self):
        self.default_api_base_url = app_config.DEEPSEEK_API_BASE_URL
        self.default_api_key = app_config.DEEPSEEK_API_KEY
        self.timeout = app_config.DEEPSEEK_REQUEST_TIMEOUT

    async def _get_endpoint_config(self, model: str) -> Dict[str, str]:
        """
        获取指定模型的端点配置。
        数据库优先 → 自定义端点 → 环境变量默认。
        """
        from src.chat.services.key_resolver import resolve_endpoint
        ep = await resolve_endpoint(
            model, "DEEPSEEK_API_KEY", "DEEPSEEK_API_BASE_URL",
            default_base_url=self.default_api_base_url,
        )
        if ep["api_key"]:
            return ep

        # 自定义端点兜底
        custom = app_config.CUSTOM_DEEPSEEK_ENDPOINTS.get(model, {})
        if custom.get("base_url") and custom.get("api_key"):
            return {"base_url": custom["base_url"], "api_key": custom["api_key"], "source": "custom_env"}

        return {"base_url": self.default_api_base_url, "api_key": "", "source": "none"}

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        model: str = "deepseek-v4-flash",
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        thinking: Optional[bool] = None,
        reasoning_effort: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        调用 DeepSeek API 生成回复。

        Args:
            messages: 对话消息列表，格式为 [{"role": "user", "content": "..."}]
            model: 模型名称，默认为 "deepseek-v4-flash"
            temperature: 温度参数，控制随机性
            max_tokens: 最大生成 token 数
            stream: 是否使用流式输出
            thinking: 是否启用思考模式（deepseek-v4-pro 专用）
            reasoning_effort: 思考深度 "low"/"medium"/"high"（deepseek-v4-pro 专用）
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
                "请在 Discord 设置中配置 API Key，或设置环境变量 DEEPSEEK_API_KEY。"
            )

        # 获取模型配置
        model_config = app_config.DEEPSEEK_MODELS.get(model, {})
        if max_tokens is None:
            max_tokens = model_config.get("max_tokens", 4096)
        if thinking is None:
            thinking = model_config.get("thinking", False)
        if reasoning_effort is None:
            reasoning_effort = model_config.get("reasoning_effort")

        # 构建请求
        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        # 思考模式配置
        if thinking:
            payload["thinking"] = {"type": "enabled"}
            if reasoning_effort:
                payload["reasoning_effort"] = reasoning_effort

        # 添加额外参数
        payload.update(kwargs)

        log.info(f"调用 DeepSeek API: model={model}, messages_count={len(messages)}, base_url={base_url}")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as e:
            log.error(f"DeepSeek API 请求失败: {e.response.status_code} - {e.response.text}")
            raise
        except httpx.RequestError as e:
            log.error(f"DeepSeek API 请求错误: {e}")
            raise

    async def generate_response_stream(
        self,
        messages: List[Dict[str, str]],
        model: str = "deepseek-v4-flash",
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        thinking: Optional[bool] = None,
        reasoning_effort: Optional[str] = None,
        **kwargs,
    ):
        """
        调用 DeepSeek API 生成流式回复。

        Args:
            messages: 对话消息列表
            model: 模型名称
            temperature: 温度参数
            max_tokens: 最大生成 token 数
            thinking: 是否启用思考模式
            reasoning_effort: 思考深度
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
                "请在 Discord 设置中配置 API Key，或设置环境变量 DEEPSEEK_API_KEY。"
            )

        # 获取模型配置
        model_config = app_config.DEEPSEEK_MODELS.get(model, {})
        if max_tokens is None:
            max_tokens = model_config.get("max_tokens", 4096)
        if thinking is None:
            thinking = model_config.get("thinking", False)
        if reasoning_effort is None:
            reasoning_effort = model_config.get("reasoning_effort")

        # 构建请求
        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        # 思考模式配置
        if thinking:
            payload["thinking"] = {"type": "enabled"}
            if reasoning_effort:
                payload["reasoning_effort"] = reasoning_effort

        # 添加额外参数
        payload.update(kwargs)

        log.info(f"调用 DeepSeek API (流式): model={model}, messages_count={len(messages)}, base_url={base_url}")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]  # 移除 "data: " 前缀
                            if data == "[DONE]":
                                break
                            yield data
        except httpx.HTTPStatusError as e:
            log.error(f"DeepSeek API 请求失败: {e.response.status_code} - {e.response.text}")
            raise
        except httpx.RequestError as e:
            log.error(f"DeepSeek API 请求错误: {e}")
            raise


# 单例实例
deepseek_service = DeepSeekService()
