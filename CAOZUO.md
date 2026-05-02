# 糯米姬 Bot 操作记录

> 日期：2026/04/27
> 模型：DeepSeek-V4-Pro（消耗约 2000 万 token，花费约 ¥1.56）

---

## 1. 记忆功能适配全部模型

**问题**：`personal_memory_service.py` 硬编码调用 Gemini 生成记忆摘要，其他模型用户永远活在当下。

**修复**：
- 新建 `summary_service.py` 统一路由，根据 provider 分发到对应服务
- DeepSeek / 硅基流动 / OpenAI 兼容模型走 `/chat/completions`
- 智谱新增专用处理
- Gemini 保留原生调用
- `SUMMARY_MODEL` 改为环境变量可配置

---

## 2. 模型注册表集中化

**问题**：可用模型列表散落在 `config.py`、`chat_config.py`、`model_router.py` 多处。

**修复**：
- 新建 `model_registry.py`，17 个模型统一元数据
- `config.py` 的 `AVAILABLE_AI_MODELS` 从注册表自动派生
- `model_router.py` 删除硬编码，改为注册表驱动

---

## 3. 工具调用全部模型适配

**问题**：9 个工具仅 Gemini 可用，DeepSeek / 硅基流动 / OpenAI 完全不传工具参数。

**修复**：
- `tool_service.py` 新增 `get_tools_for_llm()` 和 `execute_tool_call_generic()` 通用方法
- `chat_service.py` 新增 `_execute_openai_tool_loop()`，最大 5 轮
- DeepSeek / 硅基流动 / OpenAI 全部接入
- Gemini 旧方法保留，内部委托到新方法

---

## 4. DeepSeek 模型升级

- `deepseek-chat` → `deepseek-v4-flash`（温度 1.0，非思考）
- `deepseek-reasoner` → `deepseek-v4-pro`（温度 0.6，thinking 模式）
- `deepseek_service.py` 新增 `thinking` / `reasoning_effort` 参数
- 旧模型名保留为兼容别名（2026/07/24 废弃）

---

## 5. 新增 Gemini 3.1 Pro Preview

- `model_registry.py` 和 `chat_config.py` 新增 `gemini-3.1-pro-preview-custom`
- 走 CUSTOM_GEMINI_URL 反代站

---

## 6. 全局改名：类脑娘 → 糯米姬

- 50 个文件、198 处替换

---

## 7. 用户档案字段修复

**问题**：`prompt_service.py` 只从 `source_metadata.content_json` 提取字段，`personality` / `background` / `preferences` 丢失。

**修复**：提取逻辑改为先合并 `source_metadata` 本身，再解析 `content_json`。

---

## 8. 封禁通知修改

- 删除 DM 中的 Discord 邀请链接
- 文案改为 "您刺激到了权区，您已被权区封禁"

---

## 9. 人设系统规范化

- `prompts.py` 精简为仅默认女仆模板
- 人设存入 SQLite `persona_templates` 表
- 3 套人设：默认女仆（锁定）+ 2 个可编辑副本
- `prompt_service.py` 改为从数据库加载人设，内存缓存
- 管理面板新增 🎭 人设模板管理（切换 + 编辑）

---

## 10. 开发者权限

- `.env` 新增 `1340691892039585896` 到 `DEVELOPER_USER_IDS`

---

## 11. API Key 规范化

**问题**：DB 和 `.env` 都有 key，到底用哪个完全看不出来。

**修复**：
- 新建 `key_resolver.py` 统一获取入口
- 优先级：数据库（Discord UI）→ 环境变量
- 日志标记来源：`🔑 使用数据库中的 API Key (尾4位: xxxx)`
- 四大服务全部改用 key_resolver
- API fallback 默认关闭
- `.env` 格式修正（去掉引号内逗号）

---

## 12. Gemini 3.1 Pro Preview 调试

启动失败排查链：
1. 反代站 key 不匹配 → 更新 `.env` 和 DB
2. Docker 容器未加载新代码 → 清除 `.pyc` + 重建容器
3. **循环导入**：`summary_service.py` 顶层 import `gemini_service` 导致模块半初始化
4. **方法缺失**：`prompt_service.py` 重构时删除 `_get_model_specific_prompt`，但 `build_chat_prompt` 还在调用
5. Ollama 缺少 `bge-m3` 嵌入模型

全部修复后 `gemini-3.1-pro-preview-custom` 正常工作。

---

## 涉及文件

| 操作 | 文件 |
|---|---|
| 新建 | `model_registry.py`、`summary_service.py`、`key_resolver.py`、`persona_view.py`、`CAOZUO.md` |
| 修改 | `config.py`、`chat_config.py`、`prompts.py`、`prompt_service.py`、`model_router.py`、`chat_service.py`、`tool_service.py`、`deepseek_service.py`、`database.py`、`main.py`、`blacklist_admin_cog.py`、`db_management_view.py`、`chat_settings_service.py`、`personal_memory_service.py`、`.env` |
| 全局替换 | 50 个文件（类脑娘→糯米姬） |

## 最终状态

- 17 个模型可用，5 个 provider
- 9 个工具全部模型共享
- 3 套人设独立管理
- `gemini-3.1-pro-preview-custom` 正常回复
