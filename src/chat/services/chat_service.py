# -*- coding: utf-8 -*-

import discord
import json
import logging
from typing import Dict, Any, Optional, List
import discord.abc

# 导入所需的服务
from src.chat.services.gemini_service import gemini_service
from src.chat.services.deepseek_service import deepseek_service
from src.chat.services.siliconflow_service import siliconflow_service
from src.chat.services.openai_service import openai_service
from src.chat.services.context_service_test import get_context_service  # 导入测试服务
from src.chat.services.model_router import model_router
from src.chat.services.zhipu_chat_service import gemini_style_conversation_to_openai_messages
from src.chat.features.world_book.services.world_book_service import world_book_service
from src.chat.features.affection.service.affection_service import affection_service
from src.chat.features.odysseia_coin.service.coin_service import coin_service
from src.chat.utils.database import chat_db_manager
from src.chat.features.personal_memory.services.personal_memory_service import (
    personal_memory_service,
)
from src.chat.config import chat_config
from src.chat.config.chat_config import DEBUG_CONFIG
from src.chat.features.chat_settings.services.chat_settings_service import (
    chat_settings_service,
)

log = logging.getLogger(__name__)


class ChatService:
    """
    负责编排整个AI聊天响应流程。
    """

    async def should_process_message(self, message: discord.Message) -> bool:
        """
        执行前置检查，判断消息是否应该被处理，以避免不必要的“输入中”状态。
        """
        author = message.author
        guild_id = message.guild.id if message.guild else 0

        # 1. 全局聊天开关检查
        if not await chat_settings_service.is_chat_globally_enabled(guild_id):
            log.info(f"服务器 {guild_id} 全局聊天已禁用，跳过前置检查。")
            return False

        # 2. 频道/分类设置检查
        effective_config = {}
        if isinstance(message.channel, discord.abc.GuildChannel):
            effective_config = await chat_settings_service.get_effective_channel_config(
                message.channel
            )

        if not effective_config.get("is_chat_enabled", True):
            # 检查是否满足通行许可的例外条件
            pass_is_granted = False
            if isinstance(message.channel, discord.Thread) and message.channel.owner_id:
                # 修正逻辑：只有当帖主明确设置了个人CD时，才算拥有“通行许可”
                owner_id = message.channel.owner_id
                query = "SELECT thread_cooldown_seconds, thread_cooldown_duration, thread_cooldown_limit FROM user_coins WHERE user_id = ?"
                owner_config_row = await chat_db_manager._execute(
                    chat_db_manager._db_transaction, query, (owner_id,), fetch="one"
                )

                if owner_config_row:
                    has_personal_cd = owner_config_row[
                        "thread_cooldown_seconds"
                    ] is not None or (
                        owner_config_row["thread_cooldown_duration"] is not None
                        and owner_config_row["thread_cooldown_limit"] is not None
                    )
                    if has_personal_cd:
                        pass_is_granted = True
                        log.info(
                            f"帖主 {owner_id} 拥有个人CD设置（通行许可），覆盖频道 {message.channel.id} 的聊天限制。"
                        )

            # 如果没有授予通行权，则按原逻辑返回 False
            if not pass_is_granted:
                log.info(f"频道 {message.channel.id} 聊天已禁用，跳过前置检查。")
                return False

        # 3. 新版冷却时间检查
        if await chat_settings_service.is_user_on_cooldown(
            author.id, message.channel.id, effective_config
        ):
            log.info(
                f"用户 {author.id} 在频道 {message.channel.id} 处于新版冷却状态，跳过前置检查。"
            )
            return False

        # 4. 黑名单检查
        if await chat_db_manager.is_user_blacklisted(author.id, guild_id):
            log.info(f"用户 {author.id} 在服务器 {guild_id} 被拉黑，跳过前置检查。")
            return False

        return True

    async def handle_chat_message(
        self,
        message: discord.Message,
        processed_data: Dict[str, Any],
        guild_name: str,
        location_name: str,
    ) -> Optional[str]:
        """
        处理聊天消息，生成并返回AI的最终回复。

        Args:
            message (discord.Message): 原始的 discord 消息对象。
            processed_data (Dict[str, Any]): 由 MessageProcessor 处理后的数据。

        Returns:
            str: AI生成的最终回复文本。如果为 None，则表示不应回复。
        """
        author = message.author
        guild_id = message.guild.id if message.guild else 0

        # --- 获取最新的有效配置 ---
        effective_config = {}
        if isinstance(message.channel, discord.abc.GuildChannel):
            effective_config = await chat_settings_service.get_effective_channel_config(
                message.channel
            )

        # --- 个人记忆消息计数 ---
        user_profile_data = await world_book_service.get_profile_by_discord_id(
            author.id
        )
        personal_summary = None
        if user_profile_data:
            personal_summary = user_profile_data.get("personal_summary")

        user_content = processed_data["user_content"]
        replied_content = processed_data["replied_content"]
        image_data_list = processed_data["image_data_list"]

        try:
            # 2. --- 上下文与知识库检索 ---
            # 获取频道历史上下文
            # 使用新的测试上下文服务
            channel_context = (
                await get_context_service().get_formatted_channel_history_new(
                    message.channel.id,
                    author.id,
                    guild_id,
                    exclude_message_id=message.id,
                )
            )

            # RAG: 从世界书检索相关条目
            # --- RAG 查询优化 ---
            # 如果存在回复内容，则将其与用户当前消息合并，为RAG搜索提供更完整的上下文
            rag_query = user_content
            if replied_content:
                # replied_content 已包含 "> [回复 xxx]:" 等格式
                rag_query = f"{replied_content}\n{user_content}"

            log.info(f"为 RAG 搜索生成的查询: '{rag_query}'")

            world_book_entries = await world_book_service.find_entries(
                latest_query=rag_query,  # 使用合并后的查询
                user_id=author.id,
                guild_id=guild_id,
                user_name=author.display_name,
                conversation_history=channel_context,
            )

            # --- 新增：集中获取所有上下文数据 ---
            affection_status = await affection_service.get_affection_status(author.id)

            # 3. --- 好感度与奖励更新（前置） ---
            try:
                # 在生成回复前更新好感度，以确保日志顺序正确
                await affection_service.increase_affection_on_message(author.id)
            except Exception as aff_e:
                log.error(f"增加用户 {author.id} 的好感度时出错: {aff_e}")

            try:
                # 发放每日首次对话奖励
                if await coin_service.grant_daily_message_reward(author.id):
                    log.info(f"已为用户 {author.id} 发放每日首次对话奖励。")
            except Exception as coin_e:
                log.error(f"为用户 {author.id} 发放每日对话奖励时出错: {coin_e}")

            # 4. --- 调用AI生成回复 ---
            # PromptService 内部会处理合并用户消息的逻辑，这里我们总是传递 final_content
            # 记录发送给AI的核心上下文
            if DEBUG_CONFIG["LOG_FINAL_CONTEXT"]:
                log.info(f"发送给AI -> 最终上下文: {channel_context}")

            # --- 获取当前设置的AI模型 ---
            current_model = await chat_settings_service.get_current_ai_model()
            model_type = model_router.get_model_type(current_model)
            log.info(f"当前使用的AI模型: {current_model} (类型: {model_type})")

            # --- [新增] 根据上下文确定用于工具设置的用户ID ---
            user_id_for_settings: Optional[str] = None
            if isinstance(message.channel, discord.Thread) and message.channel.owner_id:
                user_id_for_settings = str(message.channel.owner_id)
                log.info(
                    f"消息在帖子中，将使用帖主 {user_id_for_settings} 的工具设置。"
                )
            else:
                log.info("消息不在帖子中，将使用默认工具集。")
            # --- [结束] ---

            # --- 根据模型类型调用相应的服务 ---
            if model_type == "deepseek":
                # DeepSeek 模型使用 OpenAI 兼容接口
                ai_response = await self._generate_with_deepseek(
                    user_id=author.id,
                    guild_id=guild_id,
                    message=user_content,
                    channel=message.channel,
                    replied_message=replied_content,
                    images=image_data_list if image_data_list else None,
                    user_name=author.display_name,
                    channel_context=channel_context,
                    world_book_entries=world_book_entries,
                    personal_summary=personal_summary,
                    affection_status=affection_status,
                    user_profile_data=user_profile_data,
                    guild_name=guild_name,
                    location_name=location_name,
                    model_name=current_model,
                    user_id_for_settings=user_id_for_settings,
                )
            elif model_type == "siliconflow":
                # 硅基流动 GLM-5 模型使用 OpenAI 兼容接口
                ai_response = await self._generate_with_siliconflow(
                    user_id=author.id,
                    guild_id=guild_id,
                    message=user_content,
                    channel=message.channel,
                    replied_message=replied_content,
                    images=image_data_list if image_data_list else None,
                    user_name=author.display_name,
                    channel_context=channel_context,
                    world_book_entries=world_book_entries,
                    personal_summary=personal_summary,
                    affection_status=affection_status,
                    user_profile_data=user_profile_data,
                    guild_name=guild_name,
                    location_name=location_name,
                    model_name=current_model,
                    user_id_for_settings=user_id_for_settings,
                )
            elif model_type == "openai":
                # 通用 OpenAI 兼容接口
                ai_response = await self._generate_with_openai(
                    user_id=author.id,
                    guild_id=guild_id,
                    message=user_content,
                    channel=message.channel,
                    replied_message=replied_content,
                    images=image_data_list if image_data_list else None,
                    user_name=author.display_name,
                    channel_context=channel_context,
                    world_book_entries=world_book_entries,
                    personal_summary=personal_summary,
                    affection_status=affection_status,
                    user_profile_data=user_profile_data,
                    guild_name=guild_name,
                    location_name=location_name,
                    model_name=current_model,
                    user_id_for_settings=user_id_for_settings,
                )
            else:
                # Gemini 和智谱模型使用现有逻辑
                ai_response = await gemini_service.generate_response(
                    author.id,
                    guild_id,
                    message=user_content,
                    channel=message.channel,
                    replied_message=replied_content,
                    images=image_data_list if image_data_list else None,
                    user_name=author.display_name,
                    channel_context=channel_context,
                    world_book_entries=world_book_entries,
                    personal_summary=personal_summary,
                    affection_status=affection_status,
                    user_profile_data=user_profile_data,
                    guild_name=guild_name,
                    location_name=location_name,
                    model_name=current_model,  # 传递模型名称
                    user_id_for_settings=user_id_for_settings,  # 传递用于工具设置的用户ID
                )

            if not ai_response:
                log.info(f"AI服务未返回回复（可能由于冷却），跳过用户 {author.id}。")
                return None

            # --- 新增：调用新的个人记忆服务 ---
            # 在获得AI回复后，记录这次对话并根据需要触发总结
            if user_profile_data:
                await personal_memory_service.update_and_conditionally_summarize_memory(
                    user_id=author.id,
                    user_name=author.display_name,
                    user_content=user_content,
                    ai_response=ai_response,
                )

            # 更新新系统的CD
            await chat_settings_service.update_user_cooldown(
                author.id, message.channel.id, effective_config
            )

            # 5. --- 后处理与格式化 ---
            final_response = self._format_ai_response(ai_response)

            # --- 新增：为特定工具调用添加后缀 ---
            if (
                gemini_service.last_called_tools
                and "query_tutorial_knowledge_base" in gemini_service.last_called_tools
            ):
                final_response += chat_config.TUTORIAL_SEARCH_SUFFIX
                # 清空列表，避免影响下一次对话
                gemini_service.last_called_tools = []

            # 6. --- 异步执行后续任务（不阻塞回复） ---
            # 此处现在只应包含不影响核心回复流程的日志记录等任务
            # self._log_rag_summary(author, final_content, world_book_entries, final_response)

            log.info(f"已为用户 {author.display_name} 生成AI回复: {final_response}")
            return final_response

        except Exception as e:
            log.error(f"[ChatService] 处理聊天消息时出错: {e}", exc_info=True)
            return "抱歉，处理你的消息时出现了问题，请稍后再试。"

    async def _generate_with_deepseek(
        self,
        user_id: int,
        guild_id: int,
        message: str,
        channel: Optional[Any] = None,
        replied_message: Optional[str] = None,
        images: Optional[List[Dict]] = None,
        user_name: str = "用户",
        channel_context: Optional[List[Dict]] = None,
        world_book_entries: Optional[List[Dict]] = None,
        personal_summary: Optional[str] = None,
        affection_status: Optional[Dict[str, Any]] = None,
        user_profile_data: Optional[Dict[str, Any]] = None,
        guild_name: str = "未知服务器",
        location_name: str = "未知位置",
        model_name: str = "deepseek-v4-flash",
        user_id_for_settings: Optional[str] = None,
    ) -> str:
        """
        使用 DeepSeek AI 生成回复。
        DeepSeek 使用 OpenAI 兼容接口，因此可以使用与智谱类似的逻辑。
        """
        from src.chat.services.prompt_service import prompt_service
        from src.chat.services.context_service import context_service

        try:
            # 构建对话提示
            final_conversation = await prompt_service.build_chat_prompt(
                user_name=user_name,
                message=message,
                replied_message=replied_message,
                images=images,
                channel_context=channel_context,
                world_book_entries=world_book_entries,
                affection_status=affection_status,
                personal_summary=personal_summary,
                user_profile_data=user_profile_data,
                guild_name=guild_name,
                location_name=location_name,
                model_name=model_name,
                channel=channel,
            )
            
            # 转换为 OpenAI 格式的消息
            oai_messages = gemini_style_conversation_to_openai_messages(
                final_conversation
            )
            if not oai_messages:
                return "上下文为空，无法生成回复。"

            if DEBUG_CONFIG["LOG_AI_FULL_CONTEXT"]:
                log.info(
                    "--- DeepSeek OpenAI messages ---\n%s",
                    str(oai_messages),
                )

            # 获取 DeepSeek 模型专属配置
            ds_model_config = app_config.DEEPSEEK_MODELS.get(model_name, {})
            ds_temperature = ds_model_config.get("temperature", 1.0)
            ds_thinking = ds_model_config.get("thinking", False)
            ds_reasoning_effort = ds_model_config.get("reasoning_effort")

            # 调用 DeepSeek API（含工具调用循环）
            raw_text, called_tools = await self._execute_openai_tool_loop(
                messages=oai_messages,
                generate_fn=lambda **kw: deepseek_service.generate_response(
                    model=model_name,
                    temperature=ds_temperature,
                    thinking=ds_thinking,
                    reasoning_effort=ds_reasoning_effort,
                    **kw,
                ),
                provider="deepseek",
                channel=channel,
                user_id=user_id,
                user_id_for_settings=user_id_for_settings,
                model_name=model_name,
            )

            # 统计模型使用次数
            await chat_settings_service.increment_model_usage(model_name)

            if not raw_text:
                log.error(f"DeepSeek API 未返回有效文本")
                return "抱歉，DeepSeek 模型调用出错了，请稍后再试。"

            # 更新用户对话历史
            await context_service.update_user_conversation_history(
                user_id, guild_id, message if message else "", raw_text
            )

            # 格式化响应
            formatted = self._format_ai_response(raw_text)

            # 清空工具列表
            gemini_service.last_called_tools = []

            return formatted
        except ValueError as e:
            log.error(f"DeepSeek 配置错误: {e}", exc_info=True)
            return str(e)
        except Exception as e:
            log.error(f"DeepSeek 生成失败: {e}", exc_info=True)
            return "抱歉，DeepSeek 模型调用出错了，请稍后再试。"

    async def _generate_with_siliconflow(
        self,
        user_id: int,
        guild_id: int,
        message: str,
        channel: Optional[Any] = None,
        replied_message: Optional[str] = None,
        images: Optional[List[Dict]] = None,
        user_name: str = "用户",
        channel_context: Optional[List[Dict]] = None,
        world_book_entries: Optional[List[Dict]] = None,
        personal_summary: Optional[str] = None,
        affection_status: Optional[Dict[str, Any]] = None,
        user_profile_data: Optional[Dict[str, Any]] = None,
        guild_name: str = "未知服务器",
        location_name: str = "未知位置",
        model_name: str = "glm-5-siliconflow",
        user_id_for_settings: Optional[str] = None,
    ) -> str:
        """
        使用硅基流动 GLM-5 生成回复。
        硅基流动使用 OpenAI 兼容接口。
        """
        from src.chat.services.prompt_service import prompt_service
        from src.chat.services.context_service import context_service

        try:
            # 构建对话提示
            final_conversation = await prompt_service.build_chat_prompt(
                user_name=user_name,
                message=message,
                replied_message=replied_message,
                images=images,
                channel_context=channel_context,
                world_book_entries=world_book_entries,
                affection_status=affection_status,
                personal_summary=personal_summary,
                user_profile_data=user_profile_data,
                guild_name=guild_name,
                location_name=location_name,
                model_name=model_name,
                channel=channel,
            )
            
            # 转换为 OpenAI 格式的消息
            oai_messages = gemini_style_conversation_to_openai_messages(
                final_conversation
            )
            if not oai_messages:
                return "上下文为空，无法生成回复。"

            if DEBUG_CONFIG["LOG_AI_FULL_CONTEXT"]:
                log.info(
                    "--- 硅基流动 OpenAI messages ---\n%s",
                    str(oai_messages),
                )

            # 调用硅基流动 API（含工具调用循环）
            raw_text, called_tools = await self._execute_openai_tool_loop(
                messages=oai_messages,
                generate_fn=lambda **kw: siliconflow_service.generate_response(
                    model=model_name,
                    temperature=1.0,
                    **kw,
                ),
                provider="siliconflow",
                channel=channel,
                user_id=user_id,
                user_id_for_settings=user_id_for_settings,
                model_name=model_name,
            )

            # 统计模型使用次数
            await chat_settings_service.increment_model_usage(model_name)

            if not raw_text:
                log.error(f"硅基流动 API 未返回有效文本")
                return "抱歉，硅基流动模型调用出错了，请稍后再试。"

            # 更新用户对话历史
            await context_service.update_user_conversation_history(
                user_id, guild_id, message if message else "", raw_text
            )

            # 格式化响应
            formatted = self._format_ai_response(raw_text)

            # 清空工具列表
            gemini_service.last_called_tools = []

            return formatted
        except ValueError as e:
            log.error(f"硅基流动配置错误: {e}", exc_info=True)
            return str(e)
        except Exception as e:
            log.error(f"硅基流动生成失败: {e}", exc_info=True)
            return "抱歉，硅基流动模型调用出错了，请稍后再试。"

    async def _generate_with_openai(
        self,
        user_id: int,
        guild_id: int,
        message: str,
        channel: Optional[Any] = None,
        replied_message: Optional[str] = None,
        images: Optional[List[Dict]] = None,
        user_name: str = "用户",
        channel_context: Optional[List[Dict]] = None,
        world_book_entries: Optional[List[Dict]] = None,
        personal_summary: Optional[str] = None,
        affection_status: Optional[Dict[str, Any]] = None,
        user_profile_data: Optional[Dict[str, Any]] = None,
        guild_name: str = "未知服务器",
        location_name: str = "未知位置",
        model_name: str = "openai-custom-1",
        user_id_for_settings: Optional[str] = None,
    ) -> str:
        """
        使用通用 OpenAI 兼容 API 生成回复。
        支持用户自定义的 Base URL、API Key 和模型名称。
        """
        from src.chat.services.prompt_service import prompt_service
        from src.chat.services.context_service import context_service

        try:
            # 构建对话提示
            final_conversation = await prompt_service.build_chat_prompt(
                user_name=user_name,
                message=message,
                replied_message=replied_message,
                images=images,
                channel_context=channel_context,
                world_book_entries=world_book_entries,
                affection_status=affection_status,
                personal_summary=personal_summary,
                user_profile_data=user_profile_data,
                guild_name=guild_name,
                location_name=location_name,
                model_name=model_name,
                channel=channel,
            )

            # 转换为 OpenAI 格式的消息
            oai_messages = gemini_style_conversation_to_openai_messages(
                final_conversation
            )
            if not oai_messages:
                return "上下文为空，无法生成回复。"

            if DEBUG_CONFIG["LOG_AI_FULL_CONTEXT"]:
                log.info(
                    "--- OpenAI 兼容 API messages ---\n%s",
                    str(oai_messages),
                )

            # 调用 OpenAI 兼容 API（含工具调用循环）
            raw_text, called_tools = await self._execute_openai_tool_loop(
                messages=oai_messages,
                generate_fn=lambda **kw: openai_service.generate_response(
                    model_alias=model_name,
                    temperature=1.0,
                    **kw,
                ),
                provider="openai",
                channel=channel,
                user_id=user_id,
                user_id_for_settings=user_id_for_settings,
                model_name=model_name,
            )

            # 统计模型使用次数
            await chat_settings_service.increment_model_usage(model_name)

            if not raw_text:
                log.error(f"OpenAI 兼容 API 未返回有效文本")
                return "抱歉，OpenAI 兼容模型调用出错了，请稍后再试。"

            # 更新用户对话历史
            await context_service.update_user_conversation_history(
                user_id, guild_id, message if message else "", raw_text
            )

            # 格式化响应
            formatted = self._format_ai_response(raw_text)

            # 清空工具列表
            gemini_service.last_called_tools = []

            return formatted
        except ValueError as e:
            log.error(f"OpenAI 兼容 API 配置错误: {e}", exc_info=True)
            return str(e)
        except Exception as e:
            log.error(f"OpenAI 兼容 API 生成失败: {e}", exc_info=True)
            return "抱歉，OpenAI 兼容模型调用出错了，请稍后再试。"

    # ── OpenAI 兼容工具调用循环 ──────────────────────────────

    async def _execute_openai_tool_loop(
        self,
        messages: List[Dict],
        generate_fn,
        provider: str,
        channel: Optional[Any],
        user_id: int,
        user_id_for_settings: Optional[str],
        model_name: str,
    ) -> tuple:
        """
        执行 OpenAI 兼容的工具调用循环。

        Args:
            messages: 初始对话消息列表（会被原地修改）
            generate_fn: API 调用函数，签名 (messages, tools) -> Dict (API response)
            provider: 模型 provider 类型
            channel: Discord 频道
            user_id: 当前用户 ID
            user_id_for_settings: 工具设置所属用户 ID
            model_name: 模型名称（日志用）

        Returns:
            (final_text: Optional[str], called_tool_names: List[str])
            final_text 为 None 表示超出最大调用次数
        """
        tool_service = gemini_service.tool_service
        tools = await tool_service.get_tools_for_llm(provider, user_id_for_settings)
        has_tools = bool(tools)

        max_calls = 5
        called_tools: List[str] = []

        for i in range(max_calls):
            kwargs = {"messages": messages}
            if has_tools:
                kwargs["tools"] = tools

            response = await generate_fn(**kwargs)

            if not response or "choices" not in response or not response["choices"]:
                log.error(f"[工具循环] 模型 {model_name} 返回空响应")
                return None, called_tools

            choice = response["choices"][0]
            finish_reason = choice.get("finish_reason", "stop")
            msg = choice.get("message", {})

            # 非工具调用 → 返回文本
            if finish_reason != "tool_calls" or "tool_calls" not in msg:
                content = msg.get("content", "") or ""
                return content.strip() if content else None, called_tools

            # 处理工具调用
            tool_calls = msg.get("tool_calls", [])
            if not tool_calls:
                return None, called_tools

            log.info(
                f"[工具循环] 第 {i + 1}/{max_calls} 轮: "
                f"模型请求调用 {len(tool_calls)} 个工具"
            )

            # 添加 assistant 消息（含 tool_calls）
            messages.append({
                "role": "assistant",
                "content": msg.get("content"),
                "tool_calls": tool_calls,
            })

            for tc in tool_calls:
                tc_id = tc.get("id", "")
                tc_name = tc.get("function", {}).get("name", "unknown")
                try:
                    tc_args = json.loads(
                        tc.get("function", {}).get("arguments", "{}")
                    )
                except (json.JSONDecodeError, TypeError):
                    tc_args = {}

                called_tools.append(tc_name)
                log.info(f"  → 执行工具: {tc_name}")

                result = await tool_service.execute_tool_call_generic(
                    tool_name=tc_name,
                    tool_args=tc_args,
                    channel=channel,
                    user_id=user_id,
                    user_id_for_settings=user_id_for_settings,
                )

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "content": json.dumps(result, ensure_ascii=False),
                })

            if i == max_calls - 1:
                log.warning(f"[工具循环] 达到最大调用次数 {max_calls}，终止。")
                return None, called_tools

        return None, called_tools

    def _format_ai_response(self, ai_response: str) -> str:
        """清理和格式化AI的原始回复。"""
        # 移除可能包含的自身名字前缀
        bot_name_prefix = "糯米姬:"
        if ai_response.startswith(bot_name_prefix):
            ai_response = ai_response[len(bot_name_prefix) :].lstrip()
        # 将多段回复的双换行符替换为单换行符
        return ai_response.replace("\n\n", "\n")

    async def _perform_post_response_tasks(
        self,
        author: discord.User,
        guild_id: int,
        query: str,
        rag_entries: list,
        response: str,
    ):
        """执行发送回复后的任务，如记录日志。"""
        # 好感度和奖励逻辑已前置，此处保留用于未来可能的其他后处理任务

        # 记录 RAG 诊断日志
        # self._log_rag_summary(author, query, rag_entries, response)
        pass

    def _log_rag_summary(
        self, author: discord.User, query: str, entries: list, response: str
    ):
        """生成并记录 RAG 诊断摘要日志。"""
        try:
            if entries:
                doc_details = []
                for entry in entries:
                    distance = entry.get("distance", "N/A")
                    distance_str = (
                        f"{distance:.4f}"
                        if isinstance(distance, (int, float))
                        else str(distance)
                    )
                    content = str(entry.get("content", "N/A")).replace("\n", "\n    ")
                    doc_details.append(
                        f"  - Doc ID: {entry.get('id', 'N/A')}, Distance: {distance_str}\n"
                        f"    Content: {content}"
                    )
                retrieved_docs_summary = "\n" + "\n".join(doc_details)
            else:
                retrieved_docs_summary = " N/A"

            summary_log_message = (
                f"\n--- RAG DIAGNOSTIC SUMMARY ---\n"
                f"User: {author} ({author.id})\n"
                f'Initial Query: "{query}"\n'
                f"Retrieved Docs:{retrieved_docs_summary}\n"
                f'Final AI Response: "{response}"\n'
                f"------------------------------"
            )
            log.info(summary_log_message)
        except Exception as log_e:
            log.error(f"生成 RAG 诊断摘要日志时出错: {log_e}")


# 创建一个单例
chat_service = ChatService()
