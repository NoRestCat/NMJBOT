import discord
from discord import Interaction
from discord.ui import TextInput
from typing import Callable, Awaitable, Dict, Any, List, Optional


class AIModelSettingsModal(discord.ui.Modal):
    """一个用于设置AI模型API Key的模态框。"""

    def __init__(
        self,
        *,
        title: str,
        model_name: str,
        current_api_key: Optional[str],
        current_base_url: Optional[str] = None,
        current_actual_model: Optional[str] = None,
        on_submit_callback: Callable[[Interaction, Dict[str, Any]], Awaitable[None]],
    ):
        super().__init__(title=title)
        self.on_submit_callback = on_submit_callback
        self.model_name = model_name
        self.is_openai_model = model_name.startswith("openai-")

        # 模型名称显示（只读）
        self.model_display = TextInput(
            label="AI模型",
            default=model_name,
            custom_id="model_display",
            style=discord.TextStyle.short,
            required=False,
        )
        self.model_display.disabled = True
        self.add_item(self.model_display)

        # API Key 输入框
        self.api_key_input = TextInput(
            label="API Key",
            placeholder="输入该模型的API Key（留空则使用环境变量配置）",
            default=current_api_key or "",
            custom_id="api_key_input",
            style=discord.TextStyle.short,
            required=False,
        )
        self.add_item(self.api_key_input)

        # OpenAI 兼容接口的额外配置
        if self.is_openai_model:
            # Base URL 输入框
            self.base_url_input = TextInput(
                label="API Base URL",
                placeholder="例如: https://api.openai.com/v1",
                default=current_base_url or "",
                custom_id="base_url_input",
                style=discord.TextStyle.short,
                required=False,
            )
            self.add_item(self.base_url_input)

            # 实际模型名称输入框（发送给API的model参数）
            self.actual_model_input = TextInput(
                label="模型名称(API)",
                placeholder="发送给API的实际模型名（留空则使用别名）",
                default=current_actual_model or "",
                custom_id="actual_model_input",
                style=discord.TextStyle.short,
                required=False,
            )
            self.add_item(self.actual_model_input)

    async def on_submit(self, interaction: Interaction):
        api_key = self.api_key_input.value.strip() if self.api_key_input.value else None

        settings = {
            "ai_model": self.model_name,
            "api_key": api_key,
        }

        # OpenAI 兼容接口的额外配置
        if self.is_openai_model:
            base_url = (
                self.base_url_input.value.strip()
                if hasattr(self, "base_url_input") and self.base_url_input.value
                else None
            )
            actual_model = (
                self.actual_model_input.value.strip()
                if hasattr(self, "actual_model_input") and self.actual_model_input.value
                else None
            )
            settings["base_url"] = base_url
            settings["actual_model"] = actual_model

        await self.on_submit_callback(interaction, settings)


class AIModelSelectionView(discord.ui.View):
    """用于选择AI模型的视图。"""

    def __init__(
        self,
        *,
        current_model: str,
        available_models: List[str],
        on_model_select_callback: Callable[[Interaction, str], Awaitable[None]],
        timeout: float = 180,
    ):
        super().__init__(timeout=timeout)
        self.current_model = current_model
        self.available_models = available_models
        self.on_model_select_callback = on_model_select_callback

        # 创建模型选择下拉框
        model_options = [
            discord.SelectOption(
                label=model,
                value=model,
                default=model == current_model,
            )
            for model in available_models
        ]

        self.model_select = discord.ui.Select(
            placeholder="选择AI模型",
            options=model_options,
            custom_id="ai_model_select",
        )
        self.model_select.callback = self.on_model_select
        self.add_item(self.model_select)

        # 添加自定义模型输入按钮
        self.custom_model_button = discord.ui.Button(
            label="📝 输入自定义模型名称",
            style=discord.ButtonStyle.secondary,
            custom_id="custom_model_button",
        )
        self.custom_model_button.callback = self.on_custom_model_button
        self.add_item(self.custom_model_button)

    async def on_model_select(self, interaction: Interaction):
        """处理模型选择事件。"""
        if not self.model_select.values:
            await interaction.response.defer()
            return

        selected_model = self.model_select.values[0]
        await self.on_model_select_callback(interaction, selected_model)

    async def on_custom_model_button(self, interaction: Interaction):
        """处理自定义模型名称按钮事件。"""
        # 创建一个模态框来输入自定义模型名称
        modal = CustomModelModal(
            title="输入自定义模型名称",
            on_submit_callback=self.on_custom_model_submit,
        )
        await interaction.response.send_modal(modal)

    async def on_custom_model_submit(self, interaction: Interaction, model_name: str):
        """处理自定义模型名称提交事件。"""
        if model_name:
            await self.on_model_select_callback(interaction, model_name)
        else:
            await interaction.response.send_message(
                "模型名称不能为空。", ephemeral=True
            )


class CustomModelModal(discord.ui.Modal):
    """用于输入自定义模型名称的模态框。"""

    def __init__(
        self,
        *,
        title: str,
        on_submit_callback: Callable[[Interaction, str], Awaitable[None]],
    ):
        super().__init__(title=title)
        self.on_submit_callback = on_submit_callback

        self.model_name_input = TextInput(
            label="模型名称",
            placeholder="例如: glm-5.1",
            custom_id="model_name_input",
            style=discord.TextStyle.short,
            required=True,
        )
        self.add_item(self.model_name_input)

    async def on_submit(self, interaction: Interaction):
        model_name = self.model_name_input.value.strip()
        await self.on_submit_callback(interaction, model_name)
