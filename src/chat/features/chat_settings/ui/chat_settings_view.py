import discord
from discord.ui import View, Button, Select
from discord import (
    ButtonStyle,
    SelectOption,
    Interaction,
)
from typing import List, Optional, Dict, Any

from src.chat.features.chat_settings.services.chat_settings_service import (
    chat_settings_service,
)
from src.database.services.token_usage_service import token_usage_service
from src.database.database import AsyncSessionLocal
from src.database.models import TokenUsage
from datetime import datetime
from src.chat.features.chat_settings.ui.warm_up_settings_view import WarmUpSettingsView
from src.chat.features.chat_settings.ui.cooldown_settings_view import (
    CooldownSettingsView,
)
from src.chat.services.event_service import event_service
from src.chat.features.chat_settings.ui.ai_model_settings_modal import (
    AIModelSettingsModal,
    AIModelSelectionView,
)
from src.chat.features.chat_settings.ui.speak_as_bot_modal import SpeakAsBotModal


class ChatSettingsView(View):
    """聊天设置的主UI面板"""

    def __init__(self, interaction: Interaction):
        super().__init__(timeout=300)
        self.guild = interaction.guild
        self.service = chat_settings_service
        self.settings: Dict[str, Any] = {}
        self.model_usage_counts: Dict[str, int] = {}
        self.message: Optional[discord.Message] = None
        self.factions: Optional[List[Dict[str, Any]]] = None
        self.selected_faction: Optional[str] = None
        self.token_usage: Optional[TokenUsage] = None

    async def _initialize(self):
        """异步获取设置并构建UI。"""
        if not self.guild:
            return
        self.settings = await self.service.get_guild_settings(self.guild.id)
        self.model_usage_counts = await self.service.get_model_usage_counts()
        async with AsyncSessionLocal() as session:
            self.token_usage = await token_usage_service.get_token_usage(
                session, datetime.utcnow().date()
            )
        self.factions = event_service.get_event_factions()
        self.selected_faction = event_service.get_selected_faction()
        self._create_view_items()

    @classmethod
    async def create(cls, interaction: Interaction):
        """工厂方法，用于异步创建和初始化View。"""
        view = cls(interaction)
        await view._initialize()
        return view

    def _create_view_items(self):
        """根据当前设置创建并添加所有UI组件。"""
        self.clear_items()

        # 全局开关 (第 0 行)
        global_chat_enabled = self.settings.get("global", {}).get("chat_enabled", True)
        self.add_item(
            Button(
                label=f"聊天总开关: {'开' if global_chat_enabled else '关'}",
                style=ButtonStyle.green if global_chat_enabled else ButtonStyle.red,
                custom_id="global_chat_toggle",
                row=0,
            )
        )

        warm_up_enabled = self.settings.get("global", {}).get("warm_up_enabled", True)
        self.add_item(
            Button(
                label=f"暖贴功能: {'开' if warm_up_enabled else '关'}",
                style=ButtonStyle.green if warm_up_enabled else ButtonStyle.red,
                custom_id="warm_up_toggle",
                row=0,
            )
        )

        api_fallback_enabled = self.settings.get("global", {}).get(
            "api_fallback_enabled", True
        )
        self.add_item(
            Button(
                label=f"API回退: {'开' if api_fallback_enabled else '关'}",
                style=ButtonStyle.green if api_fallback_enabled else ButtonStyle.red,
                custom_id="api_fallback_toggle",
                row=0,
            )
        )

        # 活动派系选择器 (第 1 行)
        if self.factions:
            faction_options = [
                SelectOption(
                    label="无 / 默认",
                    value="_default",
                    default=self.selected_faction is None,
                )
            ]
            for faction in self.factions:
                is_selected = self.selected_faction == faction["faction_id"]
                faction_options.append(
                    SelectOption(
                        label=f"{faction['faction_name']} ({faction['faction_id']})",
                        value=faction["faction_id"],
                        default=is_selected,
                    )
                )

            faction_select = Select(
                placeholder="设置当前活动派系人设...",
                options=faction_options,
                custom_id="faction_select",
                row=1,
            )
            faction_select.callback = self.on_faction_select
            self.add_item(faction_select)

        # 功能按钮 (第 2 行)
        self.add_item(
            Button(
                label="⏱️ 冷却设置",
                style=ButtonStyle.primary,
                custom_id="cooldown_settings",
                row=2,
            )
        )

        self.add_item(
            Button(
                label="设置暖贴频道",
                style=ButtonStyle.secondary,
                custom_id="warm_up_settings",
                row=2,
            )
        )

        self.add_item(
            Button(
                label="更换AI模型",
                style=ButtonStyle.secondary,
                custom_id="ai_model_settings",
                row=3,
            )
        )

        self.add_item(
            Button(
                label="今日Token",
                style=ButtonStyle.secondary,
                custom_id="show_token_usage",
                row=3,
            )
        )

        # 第 4 行：Embedding 设置
        self.add_item(
            Button(
                label="🧠 Embedding模型",
                style=ButtonStyle.secondary,
                custom_id="embedding_settings",
                row=4,
            )
        )

        # 第 4 行：全局工具设置
        self.add_item(
            Button(
                label="🔧 全局工具设置",
                style=ButtonStyle.secondary,
                custom_id="global_tools_settings",
                row=4,
            )
        )

        # 第 3 行：替Bot说话
        self.add_item(
            Button(
                label="💬 替Bot说话",
                style=ButtonStyle.primary,
                custom_id="speak_as_bot",
                row=3,
            )
        )

    async def _update_view(self, interaction: Interaction):
        """通过编辑附加的消息来刷新视图。"""
        await self._initialize()  # 重新获取所有数据，包括派系
        await interaction.response.edit_message(view=self)

    async def interaction_check(self, interaction: Interaction) -> bool:
        custom_id = interaction.data.get("custom_id") if interaction.data else None

        if custom_id == "global_chat_toggle":
            await self.on_global_toggle(interaction)
        elif custom_id == "warm_up_toggle":
            await self.on_warm_up_toggle(interaction)
        elif custom_id == "api_fallback_toggle":
            await self.on_api_fallback_toggle(interaction)
        elif custom_id == "cooldown_settings":
            await self.on_cooldown_settings(interaction)
        elif custom_id == "warm_up_settings":
            await self.on_warm_up_settings(interaction)
        elif custom_id == "ai_model_settings":
            await self.on_ai_model_settings(interaction)
        elif custom_id == "show_token_usage":
            await self.on_show_token_usage(interaction)
        elif custom_id == "embedding_settings":
            await self.on_embedding_settings(interaction)
        elif custom_id == "global_tools_settings":
            await self.on_global_tools_settings(interaction)
        elif custom_id == "speak_as_bot":
            await self.on_speak_as_bot(interaction)

        return True

    async def on_global_toggle(self, interaction: Interaction):
        current_state = self.settings.get("global", {}).get("chat_enabled", True)
        new_state = not current_state
        if not self.guild:
            return
        await self.service.db_manager.update_global_chat_config(
            self.guild.id, chat_enabled=new_state
        )
        await self._update_view(interaction)

    async def on_warm_up_toggle(self, interaction: Interaction):
        current_state = self.settings.get("global", {}).get("warm_up_enabled", True)
        new_state = not current_state
        if not self.guild:
            return
        await self.service.db_manager.update_global_chat_config(
            self.guild.id, warm_up_enabled=new_state
        )
        await self._update_view(interaction)

    async def on_api_fallback_toggle(self, interaction: Interaction):
        """切换 API fallback 全局设置。"""
        current_state = self.settings.get("global", {}).get(
            "api_fallback_enabled", True
        )
        new_state = not current_state
        # 更新全局设置
        await self.service.db_manager.set_global_setting(
            "api_fallback_enabled", str(new_state)
        )
        await self._update_view(interaction)

    async def on_cooldown_settings(self, interaction: Interaction):
        """切换到冷却设置视图。"""
        if not self.message:
            await interaction.response.send_message(
                "无法找到原始消息，请重新打开设置面板。", ephemeral=True
            )
            return

        await interaction.response.defer()
        cooldown_view = await CooldownSettingsView.create(interaction, self.message)
        embed = cooldown_view._create_view_items()
        await interaction.edit_original_response(
            content=None, embed=embed, view=cooldown_view
        )
        self.stop()

    async def on_warm_up_settings(self, interaction: Interaction):
        """切换到暖贴频道设置视图。"""
        if not self.message:
            await interaction.response.send_message(
                "无法找到原始消息，请重新打开设置面板。", ephemeral=True
            )
            return

        await interaction.response.defer()
        warm_up_view = await WarmUpSettingsView.create(interaction, self.message)
        await interaction.edit_original_response(
            content="管理暖贴功能启用的论坛频道：", view=warm_up_view
        )
        self.stop()

    async def on_faction_select(self, interaction: Interaction):
        """处理派系选择事件。"""
        if not interaction.data or "values" not in interaction.data:
            await interaction.response.defer()
            return

        selected_faction_id = interaction.data["values"][0]

        if selected_faction_id == "_default":
            event_service.set_selected_faction(None)
        else:
            event_service.set_selected_faction(selected_faction_id)

        await self._update_view(interaction)

    async def on_ai_model_settings(self, interaction: Interaction):
        """打开AI模型选择视图。"""
        current_model = await self.service.get_current_ai_model()
        available_models = self.service.get_available_ai_models()

        async def model_select_callback(
            select_interaction: Interaction, selected_model: str
        ):
            """处理模型选择事件，打开 API Key 设置模态框。"""
            # 获取当前模型的配置
            current_api_key = await self.service.get_api_key_for_model(selected_model)
            
            # 如果是 OpenAI 兼容模型，也获取 Base URL 和实际模型名
            current_base_url = None
            current_actual_model = None
            if selected_model.startswith("openai-"):
                current_base_url = await self.service.get_openai_base_url(selected_model)
                current_actual_model = await self.service.get_openai_model_name(selected_model)

            async def modal_callback(
                modal_interaction: Interaction, settings: Dict[str, Any]
            ):
                new_model = settings.get("ai_model")
                api_key = settings.get("api_key")

                if new_model:
                    # 设置模型
                    await self.service.set_ai_model(new_model)

                    # 设置 API Key（如果提供了）
                    if api_key:
                        await self.service.set_api_key_for_model(new_model, api_key)

                    # 如果是 OpenAI 兼容模型，保存 Base URL 和实际模型名
                    if new_model.startswith("openai-"):
                        base_url = settings.get("base_url")
                        actual_model = settings.get("actual_model")
                        if base_url:
                            await self.service.set_openai_base_url(new_model, base_url)
                        if actual_model:
                            await self.service.set_openai_model_name(new_model, actual_model)

                    # 构建回复消息
                    response_parts = [f"✅ 已成功将AI模型更换为: **{new_model}**"]
                    if api_key:
                        response_parts.append("并更新了 API Key")
                    if settings.get("base_url"):
                        response_parts.append("，设置了 Base URL")
                    if settings.get("actual_model"):
                        response_parts.append(f"，API模型名: {settings['actual_model']}")

                    if not api_key and not settings.get("base_url"):
                        # 检查是否有已保存的 API Key
                        existing_key = await self.service.get_api_key_for_model(new_model)
                        if existing_key:
                            response_parts.append("（使用已保存的 API Key）")
                        else:
                            response_parts.append("（使用环境变量配置）")

                    await modal_interaction.response.send_message(
                        " ".join(response_parts),
                        ephemeral=True,
                    )
                else:
                    await modal_interaction.response.send_message(
                        "❌ 没有选择任何模型。", ephemeral=True
                    )

            modal = AIModelSettingsModal(
                title=f"配置 {selected_model}",
                model_name=selected_model,
                current_api_key=current_api_key,
                current_base_url=current_base_url,
                current_actual_model=current_actual_model,
                on_submit_callback=modal_callback,
            )
            await select_interaction.response.send_modal(modal)

        view = AIModelSelectionView(
            current_model=current_model,
            available_models=available_models,
            on_model_select_callback=model_select_callback,
        )
        await interaction.response.send_message(
            "请选择要使用的 AI 模型：", view=view, ephemeral=True
        )

    async def on_show_token_usage(self, interaction: Interaction):
        """显示今天的 Token 使用情况。"""
        if not self.token_usage:
            await interaction.response.send_message(
                "今天还没有 Token 使用记录。", ephemeral=True
            )
            return

        input_tokens = self.token_usage.input_tokens or 0
        output_tokens = self.token_usage.output_tokens or 0
        total_tokens = self.token_usage.total_tokens or 0
        call_count = self.token_usage.call_count or 0
        average_per_call = total_tokens // call_count if call_count > 0 else 0
        usage_date = self.token_usage.date.strftime("%Y-%m-%d")

        embed = discord.Embed(
            title=f"📊 今日 Token 統計 ({usage_date})",
            color=discord.Color.blue(),
        )
        embed.add_field(name="📥 Input", value=f"{input_tokens:,}", inline=False)
        embed.add_field(name="📤 Output", value=f"{output_tokens:,}", inline=False)
        embed.add_field(name="📈 Total", value=f"{total_tokens:,}", inline=False)
        embed.add_field(name="🔢 呼叫次數", value=str(call_count), inline=False)
        embed.add_field(name="📊 平均每次", value=f"{average_per_call:,}", inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def on_embedding_settings(self, interaction: Interaction):
        """切换到 Embedding 模型设置视图。"""
        if not self.message:
            await interaction.response.send_message(
                "无法找到原始消息，请重新打开设置面板。", ephemeral=True
            )
            return

        await interaction.response.defer()
        from src.chat.features.chat_settings.ui.embedding_settings_view import (
            EmbeddingSettingsView,
        )

        embedding_view = await EmbeddingSettingsView.create(interaction, self.message)
        embed = embedding_view._create_embed()
        await interaction.edit_original_response(
            content=None, embed=embed, view=embedding_view
        )
        self.stop()

    async def on_global_tools_settings(self, interaction: Interaction):
        """切换到全局工具设置视图。"""
        if not self.message:
            await interaction.response.send_message(
                "无法找到原始消息，请重新打开设置面板。", ephemeral=True
            )
            return

        await interaction.response.defer()
        from src.chat.features.chat_settings.ui.global_tools_settings_view import (
            GlobalToolsSettingsView,
        )

        tools_view = await GlobalToolsSettingsView.create(interaction, self.message)
        embed = tools_view._create_embed()
        await interaction.edit_original_response(
            content=None, embed=embed, view=tools_view
        )
        self.stop()

    async def on_speak_as_bot(self, interaction: Interaction):
        """打开替Bot说话的模态框。"""
        modal = SpeakAsBotModal()
        await interaction.response.send_modal(modal)
