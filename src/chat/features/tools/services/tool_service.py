# -*- coding: utf-8 -*-
"""
工具服务模块 — 负责管理和执行工具的核心服务。

支持所有 LLM（Gemini / DeepSeek / 硅基流动 / OpenAI 兼容 / 智谱）。
"""

from google.genai import types
import discord
import inspect
import json
from typing import Optional, Dict, Callable, Any, List

import logging

from src.chat.features.tools.services.user_tool_settings_service import (
    user_tool_settings_service,
)
from src.chat.features.tools.services.global_tool_settings_service import (
    global_tool_settings_service,
)
from src.chat.features.tools.tool_declaration import ToolDeclaration
from src.chat.features.tools.llm_adapters import (
    to_gemini_tools,
    to_openai_tools,
    to_llm_tools,
)
from pydantic import BaseModel

log = logging.getLogger(__name__)


# ── Pydantic 自动转换 ──────────────────────────────────────────

def _convert_dict_to_pydantic(
    tool_args: Dict[str, Any], tool_function: Callable
) -> Dict[str, Any]:
    """将工具参数中的字典自动转为对应的 Pydantic 模型实例。"""
    sig = inspect.signature(tool_function)

    for param_name, param in sig.parameters.items():
        if param_name in ("kwargs", "args") or param_name not in tool_args:
            continue

        param_annotation = param.annotation
        if param_annotation is inspect.Parameter.empty:
            continue

        if isinstance(param_annotation, type) and issubclass(
            param_annotation, BaseModel
        ):
            arg_value = tool_args[param_name]
            if isinstance(arg_value, dict) and not isinstance(
                arg_value, param_annotation
            ):
                try:
                    tool_args[param_name] = param_annotation(**arg_value)
                    log.debug(f"自动转换: {param_name} -> {param_annotation.__name__}")
                except Exception as e:
                    log.warning(
                        f"转换参数 '{param_name}' 到 {param_annotation.__name__} 失败: {e}"
                    )

    return tool_args


# ── LLM 类型别名映射 ───────────────────────────────────────────
# model_registry provider → llm_adapters 格式名
_PROVIDER_TO_ADAPTER = {
    "deepseek": "deepseek",
    "siliconflow": "openai",
    "openai": "openai",
    "zhipu": "openai",
    "gemini": "gemini",
}


def _llm_type_for_provider(provider: str) -> str:
    return _PROVIDER_TO_ADAPTER.get(provider, "gemini")


# ── ToolService ────────────────────────────────────────────────

class ToolService:
    """跨 LLM 的工具管理与执行服务"""

    def __init__(
        self,
        bot: Optional[discord.Client],
        tool_map: Dict[str, Callable],
        tool_declarations: List[ToolDeclaration],
    ):
        self.bot = bot
        self.tool_map = tool_map
        self.tool_declarations = tool_declarations
        log.info(
            f"ToolService 已使用 {len(tool_map)} 个工具初始化: {list(tool_map.keys())}"
        )

    # ── 通用：获取工具声明（LLM 无关） ────────────────────────

    async def _get_filtered_declarations(
        self, user_id_for_settings: Optional[str] = None
    ) -> List[ToolDeclaration]:
        """获取过滤后的工具声明列表（排除全局禁用的工具）"""
        disabled_tools = await global_tool_settings_service.get_disabled_tools()
        filtered = [
            decl for decl in self.tool_declarations if decl.name not in disabled_tools
        ]
        if disabled_tools:
            log.info(
                f"全局禁用的工具: {disabled_tools}，过滤后剩余 {len(filtered)} 个"
            )
        return filtered

    # ── 通用：获取指定 LLM 格式的工具列表 ──────────────────────

    async def get_tools_for_llm(
        self,
        provider: str,
        user_id_for_settings: Optional[str] = None,
    ) -> List:
        """
        根据 provider 类型返回对应 LLM 格式的工具列表。

        Args:
            provider: "deepseek" / "siliconflow" / "openai" / "zhipu" / "gemini"
            user_id_for_settings: 用于查询工具设置的用户ID

        Returns:
            - Gemini: List[types.Tool]
            - 其他: List[Dict] (OpenAI 格式)
        """
        declarations = await self._get_filtered_declarations(user_id_for_settings)
        if not declarations:
            return []

        adapter_format = _llm_type_for_provider(provider)
        return to_llm_tools(declarations, adapter_format)

    # ── Gemini 专用（向后兼容） ─────────────────────────────────

    async def get_dynamic_tools_for_context(
        self, user_id_for_settings: Optional[str] = None
    ) -> List[types.Tool]:
        """获取 Gemini 格式的工具列表（向后兼容）"""
        return await self.get_tools_for_llm("gemini", user_id_for_settings)

    def get_tool_declarations(self) -> List[ToolDeclaration]:
        """获取原始工具声明列表"""
        return self.tool_declarations

    # ── 通用：执行工具（LLM 无关） ──────────────────────────────

    async def execute_tool_call_generic(
        self,
        tool_name: str,
        tool_args: Dict[str, Any],
        channel: Optional[discord.TextChannel] = None,
        user_id: Optional[int] = None,
        log_detailed: bool = False,
        user_id_for_settings: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        执行指定工具并返回结果字典（LLM 无关）。

        Args:
            tool_name: 工具名称
            tool_args: 工具参数字典（来自 LLM 的 JSON）
            channel: Discord 频道对象
            user_id: 当前用户 Discord ID
            log_detailed: 是否记录详细日志
            user_id_for_settings: 工具设置所属用户ID

        Returns:
            {"result": str} 或 {"error": str}
        """
        if log_detailed:
            log.info(f"--- [工具执行] 准备执行 '{tool_name}' ---")

        if not tool_name:
            return {"error": "Tool call with no name received."}

        tool_function = self.tool_map.get(tool_name)
        if not tool_function:
            return {"error": f"Tool '{tool_name}' not found."}

        # 检查全局禁用
        try:
            if await global_tool_settings_service.is_tool_disabled(tool_name):
                log.info(f"工具 '{tool_name}' 已被全局禁用，拒绝执行。")
                return {"error": f"工具 '{tool_name}' 已被管理员全局禁用。"}
        except Exception as e:
            log.error(f"检查全局工具设置时出错: {e}", exc_info=True)

        # 检查用户级禁用
        if user_id_for_settings:
            try:
                protected_tools = (
                    await global_tool_settings_service.get_protected_tools()
                )
                if tool_name not in protected_tools:
                    user_settings = (
                        await user_tool_settings_service.get_user_tool_settings(
                            user_id_for_settings
                        )
                    )
                    if user_settings and isinstance(user_settings, dict):
                        enabled_tools = user_settings.get("enabled_tools", [])
                        if enabled_tools and tool_name not in enabled_tools:
                            return {
                                "error": f"工具 '{tool_name}' 被帖子所有者禁用了。ta不让我干这个活啦!"
                            }
            except Exception as e:
                log.error(f"检查工具设置时出错: {e}", exc_info=True)

        try:
            # 注入上下文依赖
            tool_args["bot"] = self.bot

            user_id_str = str(user_id) if user_id is not None else None

            if user_id_str is not None:
                if "user_id" not in tool_args:
                    tool_args["user_id"] = user_id_str

                sig = inspect.signature(tool_function)
                if "author_id" in sig.parameters and "author_id" not in tool_args:
                    tool_args["author_id"] = user_id_str

            if channel:
                tool_args["channel"] = channel
                if channel.guild:
                    tool_args["guild"] = channel.guild
                    tool_args["guild_id"] = str(channel.guild.id)
                if isinstance(channel, discord.Thread):
                    tool_args["thread_id"] = channel.id

            if "log_detailed" in inspect.signature(tool_function).parameters:
                tool_args["log_detailed"] = log_detailed

            # 安全加固：get_yearly_summary 强制当前用户
            if tool_name == "get_yearly_summary" and user_id_str is not None:
                provided = tool_args.get("user_id")
                if provided and str(provided) != user_id_str:
                    log.warning(
                        f"检测到模型为 get_yearly_summary 提供了不同的 user_id "
                        f"({provided})，已强制覆盖为 {user_id_str}。"
                    )
                tool_args["user_id"] = user_id_str

            # 安全加固：issue_user_warning 强制当前用户
            if tool_name == "issue_user_warning" and user_id_str is not None:
                provided = tool_args.get("user_id")
                if provided and str(provided) != user_id_str:
                    log.warning(
                        f"检测到模型尝试为其他用户 ({provided}) 调用警告工具。"
                        f"已强制重定向到当前用户 ({user_id_str})。"
                    )
                    tool_args["user_id"] = user_id_str

            # user_id 别名替换
            if user_id_str is not None:
                provided = tool_args.get("user_id")
                if provided == "user":
                    tool_args["user_id"] = user_id_str
                elif provided and not str(provided).isdigit():
                    # 可能是昵称，尝试匹配
                    if channel and hasattr(channel, "guild") and channel.guild:
                        member = channel.guild.get_member(user_id)
                        if member:
                            user_names = [
                                member.display_name,
                                member.name,
                                member.global_name,
                            ]
                            user_names_lower = [
                                n.lower() for n in user_names if n
                            ]
                            provided_lower = str(provided).lower().strip()
                            if any(
                                provided_lower == name
                                or provided_lower in name
                                or name in provided_lower
                                for name in user_names_lower
                            ):
                                tool_args["user_id"] = user_id_str

            # Pydantic 自动转换
            tool_args = _convert_dict_to_pydantic(tool_args, tool_function)

            # 执行
            result = await tool_function(**tool_args)

            if isinstance(result, dict) and "image_data" in result:
                return {"image_data": result["image_data"]}

            return {"result": str(result) if result else "操作成功完成，但没有返回文本内容。"}

        except Exception as e:
            log.error(f"执行工具 '{tool_name}' 时发生意外错误。", exc_info=True)
            return {"error": f"工具执行失败: {str(e)}"}

    # ── Gemini 专用：执行工具（向后兼容） ──────────────────────

    async def execute_tool_call(
        self,
        tool_call: types.FunctionCall,
        channel: Optional[discord.TextChannel] = None,
        user_id: Optional[int] = None,
        log_detailed: bool = False,
        user_id_for_settings: Optional[str] = None,
    ) -> types.Part:
        """
        执行 Gemini 工具调用，返回 types.Part（向后兼容）。
        """
        tool_name = tool_call.name
        tool_args: Dict[str, Any] = (
            {key: value for key, value in tool_call.args.items()}
            if tool_call.args
            else {}
        )

        result = await self.execute_tool_call_generic(
            tool_name=tool_name,
            tool_args=tool_args,
            channel=channel,
            user_id=user_id,
            log_detailed=log_detailed,
            user_id_for_settings=user_id_for_settings,
        )

        # 转换为 Gemini Part
        if "image_data" in result:
            image_info = result["image_data"]
            return types.Part(
                inline_data=types.Blob(
                    mime_type=image_info.get("mime_type", "image/png"),
                    data=image_info.get("data", b""),
                )
            )

        error_msg = result.get("error")
        if error_msg:
            return types.Part.from_function_response(
                name=tool_name,
                response={"error": error_msg},
            )

        return types.Part.from_function_response(
            name=tool_name,
            response={"result": result.get("result", "")},
        )
