# API Key 管理功能设计方案

## 需求概述
在 Discord 界面中完成选择聊天模型和输入 API Key 的功能。

## 现有架构分析

### 1. 模型选择功能（已存在）
- **UI组件**: [`AIModelSettingsModal`](src/chat/features/chat_settings/ui/ai_model_settings_modal.py)
- **服务层**: [`ChatSettingsService`](src/chat/features/chat_settings/services/chat_settings_service.py)
- **数据库**: 使用 `global_settings` 表存储当前选择的模型（key: `ai_model`）

### 2. API Key 配置方式（当前）
- **环境变量**: `GOOGLE_API_KEYS_LIST`, `CUSTOM_GEMINI_API_KEY`, `ZHIPU_API_KEY`
- **配置文件**: [`chat_config.py`](src/chat/config/chat_config.py) 中的 `CUSTOM_GEMINI_ENDPOINTS`
- **服务**: [`GeminiService`](src/chat/services/gemini_service.py) 使用 `KeyRotationService` 管理密钥

### 3. 数据库存储
- **表**: `global_settings` (key-value 存储)
- **方法**: `ChatDatabaseManager.get_global_setting()` / `set_global_setting()`

## 设计方案

### 方案概述
利用现有的 `global_settings` 表存储每个模型的 API Key，无需创建新表。

### 数据存储结构
| Key | Value | 说明 |
|-----|-------|------|
| `ai_model` | `gemini-2.5-flash` | 当前选择的模型 |
| `api_key_gemini-2.5-flash` | `sk-xxx` | Gemini 2.5 Flash 的 API Key |
| `api_key_gemini-2.5-flash-custom` | `sk-xxx` | Gemini 2.5 Flash Custom 的 API Key |
| `api_key_gemini-3-pro-preview-custom` | `sk-xxx` | Gemini 3 Pro Preview Custom 的 API Key |
| `api_key_gemini-2.5-pro-custom` | `sk-xxx` | Gemini 2.5 Pro Custom 的 API Key |
| `api_key_gemini-3-flash-custom` | `sk-xxx` | Gemini 3 Flash Custom 的 API Key |
| `api_key_glm-5` | `xxx` | 智谱 GLM-5 的 API Key |

### UI 设计
修改 [`AIModelSettingsModal`](src/chat/features/chat_settings/ui/ai_model_settings_modal.py)，添加：
1. **模型选择下拉框**（替代文本输入）
2. **API Key 输入框**（显示当前模型的 API Key，支持修改）

### 服务层设计
在 [`ChatSettingsService`](src/chat/features/chat_settings/services/chat_settings_service.py) 中添加：
```python
async def get_api_key_for_model(self, model: str) -> Optional[str]:
    """获取指定模型的 API Key"""

async def set_api_key_for_model(self, model: str, api_key: str) -> None:
    """设置指定模型的 API Key"""
```

### 数据库层设计
在 [`ChatDatabaseManager`](src/chat/utils/database.py) 中添加：
```python
async def get_model_api_key(self, model: str) -> Optional[str]:
    """获取指定模型的 API Key"""

async def set_model_api_key(self, model: str, api_key: str) -> None:
    """设置指定模型的 API Key"""
```

### GeminiService 修改
修改 [`GeminiService`](src/chat/services/gemini_service.py) 的初始化逻辑：
1. 优先从数据库读取当前模型的 API Key
2. 如果数据库中没有，则回退到环境变量
3. 支持动态更新 API Key（无需重启）

## 实施步骤

### 步骤 1: 修改 AIModelSettingsModal
- 将模型输入改为 Select 下拉框
- 添加 API Key 输入框（TextInput，password 模式）
- 添加回调函数处理模型选择变化，自动更新 API Key 显示

### 步骤 2: 更新 ChatDatabaseManager
- 添加 `get_model_api_key()` 方法
- 添加 `set_model_api_key()` 方法

### 步骤 3: 更新 ChatSettingsService
- 添加 `get_api_key_for_model()` 方法
- 添加 `set_api_key_for_model()` 方法
- 修改 `get_current_ai_model()` 返回规范化的模型名称

### 步骤 4: 修改 GeminiService
- 修改初始化逻辑，支持从数据库读取 API Key
- 添加方法支持运行时更新 API Key

### 步骤 5: 测试
- 测试模型选择功能
- 测试 API Key 设置和读取
- 测试 API Key 生效性

## 注意事项

1. **安全性**: API Key 应以加密形式存储（可选，取决于安全要求）
2. **向后兼容**: 保持环境变量配置方式作为后备方案
3. **模型映射**: 确保模型名称与 `AVAILABLE_AI_MODELS` 和 `CUSTOM_GEMINI_ENDPOINTS` 中的定义一致
4. **智谱 GLM**: 智谱模型的 API Key 可能需要特殊处理（因为使用不同的配置方式）

## 相关文件清单
- [`src/chat/features/chat_settings/ui/ai_model_settings_modal.py`](src/chat/features/chat_settings/ui/ai_model_settings_modal.py)
- [`src/chat/features/chat_settings/services/chat_settings_service.py`](src/chat/features/chat_settings/services/chat_settings_service.py)
- [`src/chat/utils/database.py`](src/chat/utils/database.py)
- [`src/chat/services/gemini_service.py`](src/chat/services/gemini_service.py)
- [`src/config.py`](src/config.py)
- [`src/chat/config/chat_config.py`](src/chat/config/chat_config.py)
