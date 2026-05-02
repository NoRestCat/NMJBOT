# -*- coding: utf-8 -*-

"""
统一摘要生成服务
根据 SUMMARY_MODEL 配置自动路由到对应的 AI 服务
所有 OpenAI 兼容的模型（DeepSeek / 智谱 / 硅基流动 / 自定义）使用统一的 /chat/completions 接口
"""

import logging
from typing import Optional

from src.chat.config.chat_config import (
    SUMMARY_MODEL,
    SUMMARY_GEN_CONFIG,
    GEMINI_SUMMARY_GEN_CONFIG,
)
from src.chat.config import zhipu_glm_config
from src.chat.services.model_router import model_router
from src.chat.services.deepseek_service import deepseek_service
from src.chat.services.siliconflow_service import siliconflow_service
from src.chat.services.openai_service import openai_service
from src.chat.services.zhipu_chat_service import zhipu_chat_completion

log = logging.getLogger(__name__)


class SummaryService:
    """统一的摘要生成服务，支持所有已注册的模型"""

    async def generate_summary(
        self, prompt: str, model_name: Optional[str] = None
    ) -> Optional[str]:
        """
        使用配置的模型生成文本摘要。

        Args:
            prompt: 完整的提示词文本
            model_name: 指定模型名称，为 None 时使用 SUMMARY_MODEL

        Returns:
            生成的摘要文本，失败时返回 None
        """
        model = model_name or SUMMARY_MODEL
        model_type = model_router.get_model_type(model)

        temperature = SUMMARY_GEN_CONFIG.get("temperature", 0.3)
        max_tokens = SUMMARY_GEN_CONFIG.get("max_tokens", 8000)
        messages = [{"role": "user", "content": prompt}]

        log.info(f"摘要服务: 使用模型 {model} (类型: {model_type})")

        if model_type == "deepseek":
            return await self._generate_via_openai_compatible(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                service_name="DeepSeek",
                generate_fn=deepseek_service.generate_response,
            )
        elif model_type == "siliconflow":
            return await self._generate_via_openai_compatible(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                service_name="硅基流动",
                generate_fn=siliconflow_service.generate_response,
            )
        elif model_type == "openai":
            return await self._generate_via_openai_compatible(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                service_name="OpenAI 兼容",
                generate_fn=lambda m, mod, temp, mt: openai_service.generate_response(
                    messages=m,
                    model_alias=mod,
                    temperature=temp,
                    max_tokens=mt,
                ),
            )
        elif model_type == "zhipu":
            return await self._generate_via_zhipu(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        elif model_type == "gemini":
            from src.chat.services.gemini_service import gemini_service  # 延迟导入避免循环
            try:
                return await gemini_service.generate_simple_response(
                    prompt=prompt,
                    generation_config=GEMINI_SUMMARY_GEN_CONFIG,
                    model_name=model,
                )
            except Exception as e:
                log.error(f"摘要服务 (Gemini): 请求失败 - {e}", exc_info=True)
                return None
        else:
            log.error(f"摘要服务: 不支持的模型类型 {model_type} (模型: {model})")
            return None

    async def _generate_via_zhipu(
        self,
        messages: list,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> Optional[str]:
        """通过智谱 OpenAI 兼容接口生成摘要"""
        try:
            raw_text, usage = await zhipu_chat_completion(
                base_url=zhipu_glm_config.API_BASE_URL,
                api_key=zhipu_glm_config.API_KEY,
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                thinking=zhipu_glm_config.get_thinking_payload(),
                timeout=float(zhipu_glm_config.REQUEST_TIMEOUT),
            )
            if raw_text:
                log.info(f"摘要服务 (智谱): 成功生成摘要，长度 {len(raw_text)} 字符")
                return raw_text
            log.error("摘要服务 (智谱): 返回空文本")
            return None
        except Exception as e:
            log.error(f"摘要服务 (智谱): 请求失败 - {e}", exc_info=True)
            return None

    async def _generate_via_openai_compatible(
        self,
        messages: list,
        model: str,
        temperature: float,
        max_tokens: int,
        service_name: str,
        generate_fn,
    ) -> Optional[str]:
        """通过 OpenAI 兼容接口调用模型并提取回复文本"""
        try:
            response = await generate_fn(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            if "choices" in response and len(response["choices"]) > 0:
                text = response["choices"][0]["message"]["content"]
                log.info(f"摘要服务 ({service_name}): 成功生成摘要，长度 {len(text)} 字符")
                return text

            log.error(f"摘要服务 ({service_name}): 响应格式异常: {response}")
            return None
        except ValueError as e:
            log.error(f"摘要服务 ({service_name}): 配置错误 - {e}")
            return None
        except Exception as e:
            log.error(f"摘要服务 ({service_name}): 请求失败 - {e}", exc_info=True)
            return None


# 单例实例
summary_service = SummaryService()
