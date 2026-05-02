# -*- coding: utf-8 -*-

import discord
import logging
from typing import Optional, Dict, Any, List

from src.chat.utils.database import chat_db_manager

log = logging.getLogger(__name__)


class PersonaEditModal(discord.ui.Modal):
    """编辑人设模板的模态框"""

    def __init__(
        self,
        persona: Dict[str, Any],
        parent_view: "PersonaManagementView",
    ):
        self.persona = persona
        self.parent_view = parent_view
        persona_name = persona.get("display_name", persona["id"])
        super().__init__(title=f"编辑 {persona_name} - 人设")

        self.display_name_input = discord.ui.TextInput(
            label="显示名称",
            default=persona.get("display_name", ""),
            placeholder="人设显示名称",
            style=discord.TextStyle.short,
            required=True,
            max_length=64,
        )
        self.add_item(self.display_name_input)

        self.system_prompt_input = discord.ui.TextInput(
            label="SYSTEM_PROMPT (核心人设)",
            default=persona.get("system_prompt", ""),
            placeholder="人设核心定义...",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=4000,
        )
        self.add_item(self.system_prompt_input)

        self.final_instruction_input = discord.ui.TextInput(
            label="FINAL_INSTRUCTION (行为指导)",
            default=persona.get("final_instruction", ""),
            placeholder="行为指导...",
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=4000,
        )
        self.add_item(self.final_instruction_input)

    async def on_submit(self, interaction: discord.Interaction):
        pid = self.persona["id"]
        display_name = self.display_name_input.value.strip()
        system_prompt = self.system_prompt_input.value
        final_instruction = self.final_instruction_input.value

        try:
            await chat_db_manager.update_persona(
                pid, display_name, system_prompt, final_instruction
            )
            await interaction.response.send_message(
                f"人设 **{display_name}** 已更新。", ephemeral=True
            )

            # 清除 prompt_service 缓存
            from src.chat.services.prompt_service import prompt_service
            prompt_service._cache_persona_id = None
            prompt_service._persona_cache = None
        except Exception as e:
            log.error(f"更新人设失败: {e}", exc_info=True)
            await interaction.response.send_message(
                f"更新失败: {e}", ephemeral=True
            )

        # 刷新列表
        await self.parent_view.refresh(interaction)


class PersonaManagementView(discord.ui.View):
    """人设模板管理视图"""

    def __init__(self, author_id: int, message: discord.Message, parent_view: discord.ui.View):
        super().__init__(timeout=300)
        self.author_id = author_id
        self.message = message
        self.parent_view = parent_view

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("你不能操作这个视图。", ephemeral=True)
            return False
        return True

    async def refresh(self, interaction: discord.Interaction):
        """刷新视图"""
        self.clear_items()
        await self._build_components()
        embed = await self._build_embed()
        await interaction.response.edit_message(embed=embed, view=self)

    async def _build_embed(self) -> discord.Embed:
        personas = await chat_db_manager.get_all_personas()
        current_id = await chat_db_manager.get_current_persona_id()

        embed = discord.Embed(
            title="🎭 人设模板管理",
            description="选择一个已激活，或点击按钮编辑自定义人设。",
            color=discord.Color.purple(),
        )

        for p in personas:
            pid = p["id"]
            name = p["display_name"]
            editable = bool(p["is_editable"])
            active_mark = " ✅ 当前" if pid == current_id else ""
            sys_len = len(p.get("system_prompt", "")) if p.get("system_prompt") else 0

            label = f"{'✏️' if editable else '🔒'} {name}{active_mark}"
            embed.add_field(
                name=label,
                value=f"ID: `{pid}` | SYSTEM_PROMPT: {sys_len} 字符",
                inline=False,
            )

        return embed

    async def _build_components(self):
        personas = await chat_db_manager.get_all_personas()
        current_id = await chat_db_manager.get_current_persona_id()

        # 人设选择下拉框
        options = []
        for p in personas:
            active = p["id"] == current_id
            options.append(
                discord.SelectOption(
                    label=p["display_name"],
                    value=p["id"],
                    description=f"{'可编辑' if p['is_editable'] else '默认'} | {'当前使用中' if active else ''}",
                    default=active,
                )
            )

        select = discord.ui.Select(
            placeholder="选择要激活的人设...",
            options=options,
            custom_id="persona_select",
        )
        select.callback = self._on_select
        self.add_item(select)

        # 编辑按钮（仅对可编辑人设）
        for p in personas:
            if p["is_editable"] and p["id"] == current_id:
                btn = discord.ui.Button(
                    label=f"编辑 {p['display_name']}",
                    style=discord.ButtonStyle.primary,
                    custom_id=f"edit_persona_{p['id']}",
                    row=2,
                )
                btn.callback = self._make_edit_callback(p)
                self.add_item(btn)

        # 返回按钮
        back_btn = discord.ui.Button(
            label="返回",
            style=discord.ButtonStyle.secondary,
            custom_id="persona_back",
            row=3,
        )
        back_btn.callback = self._on_back
        self.add_item(back_btn)

    async def _on_select(self, interaction: discord.Interaction):
        if not interaction.data or "values" not in interaction.data:
            await interaction.response.defer()
            return

        pid = interaction.data["values"][0]
        await chat_db_manager.set_current_persona_id(pid)

        # 清除缓存
        from src.chat.services.prompt_service import prompt_service
        prompt_service._cache_persona_id = None
        prompt_service._persona_cache = None

        await self.refresh(interaction)

    def _make_edit_callback(self, persona: Dict[str, Any]):
        async def callback(interaction: discord.Interaction):
            modal = PersonaEditModal(persona, self)
            await interaction.response.send_modal(modal)
        return callback

    async def _on_back(self, interaction: discord.Interaction):
        await interaction.response.defer()
        if self.parent_view and self.message:
            await self.parent_view.update_view()

    async def update_view(self):
        """初次展示"""
        embed = await self._build_embed()
        self.clear_items()
        await self._build_components()
        if self.message:
            await self.message.edit(embed=embed, view=self)
