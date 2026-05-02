# -*- coding: utf-8 -*-

"""
集中式 AI 模型注册表

定义所有可选模型的元数据，作为 model_router、UI、config 的唯一真相源。

添加新模型只需在此文件中新增一条记录即可，无需修改 router 或其他文件。
"""


# ── 模型注册表 ─────────────────────────────────────────────────
# 每个模型一条记录，key 为模型 ID（Discord UI 中的选项值）。
# 字段说明:
#   provider:   路由类型 → gemini / zhipu / deepseek / siliconflow / openai
#   api_env:    提供 API Key 的环境变量名
#   base_url_env: 提供 Base URL 的环境变量名（可选）
#   real_model: 发送给 API 的实际模型名称（可选，默认与 key 相同）
#   max_tokens: 默认最大输出 token 数（可选）
#   aliases_to: 若为别名，指向实际模型 ID（可选）
# ────────────────────────────────────────────────────────────────

MODEL_REGISTRY = {
    # ═══════════════════════════════════════════════════════════
    # Google Gemini — 官方 API
    # 需要 GOOGLE_API_KEYS_LIST（逗号分隔的多密钥列表）
    # ═══════════════════════════════════════════════════════════
    "gemini-2.5-flash": {
        "provider": "gemini",
        "display_name": "Gemini 2.5 Flash (官方)",
        "api_env": "GOOGLE_API_KEYS_LIST",
        "max_tokens": 6000,
    },
    "gemini-flash-latest": {
        "provider": "gemini",
        "display_name": "Gemini Flash (latest)",
        "api_env": "GOOGLE_API_KEYS_LIST",
        "aliases_to": "gemini-2.5-flash",
    },

    # ═══════════════════════════════════════════════════════════
    # Google Gemini — 自定义端点 / 代理
    # 需要 CUSTOM_GEMINI_URL（base_url）+ CUSTOM_GEMINI_API_KEY（api_key）
    # 典型用途: Cloudflare Worker / 公益站 代理
    # ═══════════════════════════════════════════════════════════
    "gemini-2.5-flash-custom": {
        "provider": "gemini",
        "display_name": "Gemini 2.5 Flash (自定义端点)",
        "api_env": "CUSTOM_GEMINI_API_KEY",
        "base_url_env": "CUSTOM_GEMINI_URL",
        "real_model": "gemini-2.5-flash",
        "max_tokens": 6000,
    },
    "gemini-2.5-pro-custom": {
        "provider": "gemini",
        "display_name": "Gemini 2.5 Pro (自定义端点)",
        "api_env": "CUSTOM_GEMINI_API_KEY",
        "base_url_env": "CUSTOM_GEMINI_URL",
        "real_model": "gemini-2.5-pro",
        "max_tokens": 6000,
    },
    "gemini-3-pro-preview-custom": {
        "provider": "gemini",
        "display_name": "Gemini 3 Pro Preview (自定义端点)",
        "api_env": "CUSTOM_GEMINI_API_KEY",
        "base_url_env": "CUSTOM_GEMINI_URL",
        "real_model": "gemini-3-pro-preview",
        "max_tokens": 6000,
    },
    "gemini-3.1-pro-preview-custom": {
        "provider": "gemini",
        "display_name": "Gemini 3.1 Pro Preview (自定义端点)",
        "api_env": "CUSTOM_GEMINI_API_KEY",
        "base_url_env": "CUSTOM_GEMINI_URL",
        "real_model": "gemini-3.1-pro-preview",
        "max_tokens": 6000,
    },
    "gemini-3-flash-custom": {
        "provider": "gemini",
        "display_name": "Gemini 3 Flash (自定义端点)",
        "api_env": "CUSTOM_GEMINI_API_KEY",
        "base_url_env": "CUSTOM_GEMINI_URL",
        "real_model": "gemini-3-flash-preview",
        "max_tokens": 6000,
    },

    # ═══════════════════════════════════════════════════════════
    # 智谱 AI（BigModel）
    # 需要 ZHIPU_API_KEY
    # OpenAI 兼容接口: POST {ZHIPU_API_BASE_URL}/chat/completions
    # ═══════════════════════════════════════════════════════════
    "glm-5": {
        "provider": "zhipu",
        "display_name": "GLM-5 (智谱官方)",
        "api_env": "ZHIPU_API_KEY",
        "base_url_env": "ZHIPU_API_BASE_URL",
    },
    "glm-5.1": {
        "provider": "zhipu",
        "display_name": "GLM-5.1 (智谱官方)",
        "api_env": "ZHIPU_API_KEY",
        "base_url_env": "ZHIPU_API_BASE_URL",
    },

    # ═══════════════════════════════════════════════════════════
    # DeepSeek
    # 需要 DEEPSEEK_API_KEY
    # OpenAI 兼容接口: POST {DEEPSEEK_API_BASE_URL}/chat/completions
    # deepseek-chat / deepseek-reasoner 将于 2026/07/24 弃用
    # ═══════════════════════════════════════════════════════════
    "deepseek-v4-flash": {
        "provider": "deepseek",
        "display_name": "DeepSeek-V4 Flash (非思考)",
        "api_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_API_BASE_URL",
        "max_tokens": 65536,
        "temperature": 1.0,
        "thinking": False,
    },
    "deepseek-v4-pro": {
        "provider": "deepseek",
        "display_name": "DeepSeek-V4 Pro (思考模式)",
        "api_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_API_BASE_URL",
        "max_tokens": 65536,
        "temperature": 0.6,
        "thinking": True,
        "reasoning_effort": "high",
    },
    # 旧模型名保留为别名（2026/07/24 后移除）
    "deepseek-chat": {
        "provider": "deepseek",
        "display_name": "DeepSeek-V4 Flash (非思考)",
        "api_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_API_BASE_URL",
        "max_tokens": 65536,
        "temperature": 1.0,
        "thinking": False,
        "aliases_to": "deepseek-v4-flash",
    },
    "deepseek-reasoner": {
        "provider": "deepseek",
        "display_name": "DeepSeek-V4 Pro (思考模式)",
        "api_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_API_BASE_URL",
        "max_tokens": 65536,
        "temperature": 0.6,
        "thinking": True,
        "reasoning_effort": "high",
        "aliases_to": "deepseek-v4-pro",
    },

    # ═══════════════════════════════════════════════════════════
    # 硅基流动（SiliconFlow）
    # 需要 SILICONFLOW_API_KEY
    # OpenAI 兼容接口: POST {SILICONFLOW_API_BASE_URL}/chat/completions
    # ═══════════════════════════════════════════════════════════
    "glm-5-siliconflow": {
        "provider": "siliconflow",
        "display_name": "GLM-5 (硅基流动)",
        "api_env": "SILICONFLOW_API_KEY",
        "base_url_env": "SILICONFLOW_API_BASE_URL",
        "real_model": "Pro/zai-org/GLM-5",
        "max_tokens": 65536,
    },

    # ═══════════════════════════════════════════════════════════
    # OpenAI 兼容自定义 — 3 个自定义槽位
    # 每个槽位需独立配置: {slot}_BASE_URL + {slot}_API_KEY + {slot}_MODEL
    # 可在 Discord 设置中动态覆盖
    # ═══════════════════════════════════════════════════════════
    "openai-custom-1": {
        "provider": "openai",
        "display_name": "OpenAI 兼容 #1 (自定义)",
        "api_env": "OPENAI_CUSTOM_1_API_KEY",
        "base_url_env": "OPENAI_CUSTOM_1_BASE_URL",
        "model_env": "OPENAI_CUSTOM_1_MODEL",
    },
    "openai-custom-2": {
        "provider": "openai",
        "display_name": "OpenAI 兼容 #2 (自定义)",
        "api_env": "OPENAI_CUSTOM_2_API_KEY",
        "base_url_env": "OPENAI_CUSTOM_2_BASE_URL",
        "model_env": "OPENAI_CUSTOM_2_MODEL",
    },
    "openai-custom-3": {
        "provider": "openai",
        "display_name": "OpenAI 兼容 #3 (自定义)",
        "api_env": "OPENAI_CUSTOM_3_API_KEY",
        "base_url_env": "OPENAI_CUSTOM_3_BASE_URL",
        "model_env": "OPENAI_CUSTOM_3_MODEL",
    },
}

# ── 从注册表自动派生 ──────────────────────────────────────────
AVAILABLE_MODEL_IDS = list(MODEL_REGISTRY.keys())
PROVIDER_TYPES = frozenset(m["provider"] for m in MODEL_REGISTRY.values())


def get_model_metadata(model_id: str) -> dict:
    """获取指定模型的元数据，若不存在返回空 dict"""
    return MODEL_REGISTRY.get(model_id, {})


def get_model_provider(model_id: str) -> str:
    """
    获取模型的路由类型。

    Returns:
        "gemini" / "zhipu" / "deepseek" / "siliconflow" / "openai"
        未知模型返回 "gemini"（向后兼容默认行为）
    """
    m = MODEL_REGISTRY.get(model_id)
    return m["provider"] if m else "gemini"


def get_models_by_provider(provider: str) -> list:
    """获取指定 provider 类型的所有模型 ID"""
    return [k for k, v in MODEL_REGISTRY.items() if v["provider"] == provider]
