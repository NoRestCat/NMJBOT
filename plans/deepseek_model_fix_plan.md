# DeepSeek 模型路由修复计划

## 问题分析

### 现象
用户选择 DeepSeek 模型后，第一次回复成功，但后续回复又使用了 Gemini 模型。

### 根本原因

1. **缺少模型路由逻辑**
   - [`chat_service.py:204`](src/chat/services/chat_service.py:204) 直接调用 `gemini_service.generate_response`
   - 无论选择什么模型，都会调用 Gemini 服务

2. **Gemini 服务未处理 DeepSeek 模型**
   - [`gemini_service.py:677-848`](src/chat/services/gemini_service.py:677-848) 只处理：
     - 智谱 GLM 模型（通过 `zhipu_glm_config.is_zhipu_ui_model()`）
     - 自定义 Gemini 端点（通过 `CUSTOM_GEMINI_ENDPOINTS`）
   - DeepSeek 模型落入默认的官方 API 路径，导致错误或回退

3. **DeepSeek 服务未被调用**
   - [`deepseek_service.py`](src/chat/services/deepseek_service.py) 已定义但从未被使用
   - 没有代码调用 `deepseek_service.generate_response`

4. **模型持久化正常**
   - 模型选择通过 `global_settings` 表的 `ai_model` 键正确保存
   - [`chat_settings_service.py:283-293`](src/chat/features/chat_settings/services/chat_settings_service.py:283-293) 的 `get_current_ai_model()` 和 `set_ai_model()` 方法正常工作

## 修复方案

### 方案概述

创建一个统一的模型路由分发器，根据模型名称将请求路由到相应的 AI 服务。

### 架构设计

```mermaid
flowchart TD
    A[用户消息] --> B[chat_service.handle_chat_message]
    B --> C[获取当前模型: get_current_ai_model]
    C --> D{模型类型判断}
    
    D -->|deepseek-chat/deepseek-reasoner| E[deepseek_service]
    D -->|glm-5| F[zhipu_chat_service]
    D -->|gemini-*| G[gemini_service]
    
    E --> H[AI回复]
    F --> H
    G --> H
    
    H --> I[返回给用户]
```

### 实现步骤

#### 1. 创建模型路由分发器（推荐）

创建新文件 `src/chat/services/model_router.py`：

```python
"""
模型路由分发器
根据模型名称将请求路由到相应的 AI 服务
"""

import logging
from typing import Optional, Dict, Any
from src.chat.config import chat_config as app_config
from src.chat.config import zhipu_glm_config

log = logging.getLogger(__name__)


class ModelRouter:
    """模型路由分发器"""
    
    @staticmethod
    def is_deepseek_model(model_name: str) -> bool:
        """判断是否为 DeepSeek 模型"""
        if not model_name:
            return False
        return model_name in ["deepseek-chat", "deepseek-reasoner"]
    
    @staticmethod
    def is_zhipu_model(model_name: str) -> bool:
        """判断是否为智谱模型"""
        if not model_name:
            return False
        return zhipu_glm_config.is_zhipu_ui_model(model_name)
    
    @staticmethod
    def is_gemini_model(model_name: str) -> bool:
        """判断是否为 Gemini 模型"""
        if not model_name:
            return False
        # Gemini 模型以 gemini- 开头，或在自定义端点中
        return (
            model_name.startswith("gemini-") or
            model_name in app_config.CUSTOM_GEMINI_ENDPOINTS
        )
    
    @staticmethod
    def get_model_type(model_name: str) -> str:
        """获取模型类型"""
        if ModelRouter.is_deepseek_model(model_name):
            return "deepseek"
        elif ModelRouter.is_zhipu_model(model_name):
            return "zhipu"
        elif ModelRouter.is_gemini_model(model_name):
            return "gemini"
        else:
            log.warning(f"未知模型类型: {model_name}，默认使用 Gemini")
            return "gemini"


# 单例实例
model_router = ModelRouter()
```

#### 2. 修改 chat_service.py 使用路由器

在 [`chat_service.py`](src/chat/services/chat_service.py) 中：

```python
# 导入路由器和 deepseek_service
from src.chat.services.model_router import model_router
from src.chat.services.deepseek_service import deepseek_service
from src.chat.services.zhipu_chat_service import zhipu_chat_completion
```

修改 `handle_chat_message` 方法中的 AI 调用部分（约第189-221行）：

```python
# --- 获取当前设置的AI模型 ---
current_model = await chat_settings_service.get_current_ai_model()
model_type = model_router.get_model_type(current_model)
log.info(f"当前使用的AI模型: {current_model} (类型: {model_type})")

# --- 根据模型类型调用相应的服务 ---
if model_type == "deepseek":
    # 调用 DeepSeek 服务
    # 注意：需要将参数转换为 DeepSeek 服务接受的格式
    ai_response = await deepseek_service.generate_response(
        messages=...  # 转换为 OpenAI 格式的消息
        model=current_model,
        temperature=...,
        max_tokens=...,
    )
elif model_type == "zhipu":
    # 调用智谱服务（已在 gemini_service._generate_with_zhipu 中实现）
    ai_response = await gemini_service.generate_response(
        ...  # 现有参数
        model_name=current_model,
    )
else:  # gemini
    # 调用 Gemini 服务
    ai_response = await gemini_service.generate_response(
        ...  # 现有参数
        model_name=current_model,
    )
```

#### 3. 统一服务接口（可选但推荐）

为了使不同服务的接口一致，可以考虑：

- 为 `deepseek_service.generate_response` 添加与 `gemini_service.generate_response` 相同的参数
- 或创建一个适配器层，将参数转换为各服务所需的格式

#### 4. 在 gemini_service 中添加 DeepSeek 路由（替代方案）

如果不想创建单独的路由器，也可以在 `gemini_service.generate_response` 中添加 DeepSeek 处理：

```python
# DeepSeek 模型
if model_name and model_name in ["deepseek-chat", "deepseek-reasoner"]:
    from src.chat.services.deepseek_service import deepseek_service
    # 转换参数并调用 DeepSeek 服务
    messages = self._prepare_messages_for_deepseek(...)
    response = await deepseek_service.generate_response(
        messages=messages,
        model=model_name,
        ...
    )
    return response["choices"][0]["message"]["content"]
```

### 推荐方案

**推荐使用方案 1（创建模型路由分发器）**，原因：

1. **清晰的职责分离**：路由逻辑独立于各个 AI 服务
2. **易于维护**：添加新模型类型只需在路由器中添加判断
3. **可扩展性**：未来可以轻松添加更多 AI 服务提供商
4. **可测试性**：路由逻辑可以独立测试

### 需要注意的问题

1. **参数格式差异**：不同服务可能需要不同的参数格式，需要适配
2. **错误处理**：各服务的错误类型和处理方式可能不同
3. **功能差异**：DeepSeek 服务可能不支持 Gemini 的某些功能（如工具调用、图片处理等）
4. **API Key 管理**：确保 DeepSeek 的 API Key 正确配置和获取

### 测试计划

1. 测试选择 DeepSeek 模型后，连续多次对话都使用 DeepSeek
2. 测试切换模型后，新模型正确生效
3. 测试 DeepSeek 模型的 API Key 配置功能
4. 测试各种错误场景（API Key 无效、网络错误等）
