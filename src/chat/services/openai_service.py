# -*- coding: utf-8 -*-

"""
通用 OpenAI 兼容 API 服务类
支持任意 OpenAI 兼容接口的自定义站点配置
"""

import os
import logging
import httpx
from typing import Optional, Dict, List, Any

from src.chat.config import chat_config as app_config
from src.chat.features.chat_settings.services.chat_settings_service import (
    chat_settings_service,
)

log = logging.getLogger(__name__)


class OpenAIService:
    """通用 OpenAI 兼容 API 服务类"""

    def __init__(self):
        self.timeout = 120  # OpenAI 兼容接口默认超时时间

    async def _get_endpoint_config(self, model_alias: str) -> Dict[str, str]:
        """
        获取指定模型别名的端点配置。

        优先级:
        1. 数据库中的自定义配置 (base_url, api_key, model_name)
        2. 默认环境变量配置
        """
        # 数据库配置
        db_api_key = await chat_settings_service.get_api_key_for_model(model_alias)
        db_base_url = await chat_settings_service.get_openai_base_url(model_alias)
        db_model_name = await chat_settings_service.get_openai_model_name(model_alias)

        if db_base_url and db_api_key:
            return {
                "base_url": db_base_url.rstrip("/"),
                "api_key": db_api_key,
                "model_name": db_model_name or model_alias,
                "source": "database",
            }

        # 环境变量兜底
        slot_num = model_alias.replace("openai-custom-", "")
        env_key_name = f"OPENAI_CUSTOM_{slot_num}_API_KEY"
        env_base_url_name = f"OPENAI_CUSTOM_{slot_num}_BASE_URL"
        env_model_name = f"OPENAI_CUSTOM_{slot_num}_MODEL"

        from src.chat.services.key_resolver import resolve_endpoint
        ep = await resolve_endpoint(model_alias, env_key_name, env_base_url_name)
        if ep["api_key"]:
            return {
                "base_url": ep["base_url"],
                "api_key": ep["api_key"],
                "model_name": os.getenv(env_model_name, model_alias),
                "source": ep["source"],
            }

        return {"base_url": "", "api_key": "", "model_name": model_alias, "source": "none"}

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        model_alias: str = "openai-custom-1",
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        调用 OpenAI 兼容 API 生成回复。

        Args:
            messages: 对话消息列表，格式为 [{"role": "user", "content": "..."}]
            model_alias: 模型别名 (如 "openai-custom-1")
            temperature: 温度参数，控制随机性
            max_tokens: 最大生成 token 数
            stream: 是否使用流式输出
            **kwargs: 其他参数

        Returns:
            API 响应的 JSON 数据

        Raises:
            ValueError: 当 API Key 或 Base URL 未配置时
            httpx.HTTPError: 当 API 请求失败时
        """
        endpoint_config = await self._get_endpoint_config(model_alias)
        base_url = endpoint_config["base_url"]
        api_key = endpoint_config["api_key"]
        actual_model_name = endpoint_config["model_name"]

        if not base_url:
            raise ValueError(
                f"模型 '{model_alias}' 未配置 API Base URL。"
                "请在 Discord 设置中配置 Base URL。"
            )

        if not api_key:
            raise ValueError(
                f"模型 '{model_alias}' 未配置 API Key。"
                "请在 Discord 设置中配置 API Key。"
            )

        if max_tokens is None:
            max_tokens = 4096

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

        log.info(
            f"调用 OpenAI 兼容 API: alias={model_alias}, "
            f"actual_model={actual_model_name}, "
            f"messages_count={len(messages)}, "
            f"base_url={base_url}"
        )

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as e:
            log.error(
                f"OpenAI 兼容 API 请求失败: "
                f"{e.response.status_code} - {e.response.text}"
            )
            raise
        except httpx.RequestError as e:
            log.error(f"OpenAI 兼容 API 请求错误: {e}")
            raise

    async def generate_response_stream(
        self,
        messages: List[Dict[str, str]],
        model_alias: str = "openai-custom-1",
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        **kwargs,
    ):
        """
        调用 OpenAI 兼容 API 生成流式回复。

        Args:
            messages: 对话消息列表
            model_alias: 模型别名
            temperature: 温度参数
            max_tokens: 最大生成 token 数
            **kwargs: 其他参数

        Yields:
            流式响应的每个 JSON chunk
        """
        endpoint_config = await self._get_endpoint_config(model_alias)
        base_url = endpoint_config["base_url"]
        api_key = endpoint_config["api_key"]
        actual_model_name = endpoint_config["model_name"]

        if not base_url:
            raise ValueError(
                f"模型 '{model_alias}' 未配置 API Base URL。"
                "请在 Discord 设置中配置 Base URL。"
            )

        if not api_key:
            raise ValueError(
                f"模型 '{model_alias}' 未配置 API Key。"
                "请在 Discord 设置中配置 API Key。"
            )

        if max_tokens is None:
            max_tokens = 4096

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

        payload.update(kwargs)

        log.info(
            f"调用 OpenAI 兼容 API (流式): alias={model_alias}, "
            f"actual_model={actual_model_name}, "
            f"messages_count={len(messages)}"
        )

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST", url, headers=headers, json=payload
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]  # 移除 "data: " 前缀
                            if data == "[DONE]":
                                break
                            try:
                                import json

                                yield json.loads(data)
                            except json.JSONDecodeError:
                                log.warning(
                                    f"无法解析流式响应: {data}"
                                )
                                continue
        except httpx.HTTPStatusError as e:
            log.error(
                f"OpenAI 兼容 API 请求失败: "
                f"{e.response.status_code} - {e.response.text}"
            )
            raise
        except httpx.RequestError as e:
            log.error(f"OpenAI 兼容 API 请求错误: {e}")
            raise


# 单例实例
openai_service = OpenAIService()
