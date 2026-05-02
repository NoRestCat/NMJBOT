import discord
from discord import Interaction
from discord.ui import TextInput


class SpeakAsBotModal(discord.ui.Modal):
    """替Bot发送消息的模态框。"""

    def __init__(self):
        super().__init__(title="替Bot说话")

        self.channel_input = TextInput(
            label="目标频道ID",
            placeholder="输入要发送到的频道ID（留空则使用当前频道）",
            custom_id="channel_input",
            style=discord.TextStyle.short,
            required=False,
        )
        self.add_item(self.channel_input)

        self.message_input = TextInput(
            label="消息内容",
            placeholder="输入要让Bot发送的消息...",
            custom_id="message_input",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=2000,
        )
        self.add_item(self.message_input)

    async def on_submit(self, interaction: Interaction):
        bot = interaction.client
        message_content = self.message_input.value.strip()
        channel_id_str = self.channel_input.value.strip()

        if channel_id_str:
            try:
                channel_id = int(channel_id_str)
            except ValueError:
                await interaction.response.send_message(
                    "频道ID必须是数字。", ephemeral=True
                )
                return
            channel = bot.get_channel(channel_id)
            if channel is None:
                await interaction.response.send_message(
                    f"找不到频道 ID: {channel_id}，请确认ID是否正确且Bot有权限访问。",
                    ephemeral=True,
                )
                return
        else:
            channel = interaction.channel

        if channel is None:
            await interaction.response.send_message(
                "无法确定目标频道，请输入频道ID。", ephemeral=True
            )
            return

        try:
            await channel.send(message_content)
            await interaction.response.send_message(
                f"已在 {channel.mention} 发送消息。", ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                f"Bot没有在 {channel.mention} 发送消息的权限。", ephemeral=True
            )
        except discord.HTTPException as e:
            await interaction.response.send_message(
                f"发送消息失败: {e}", ephemeral=True
            )
