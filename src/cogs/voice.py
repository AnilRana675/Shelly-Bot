import disnake
from disnake.ext import commands
import logging
import asyncio
from src.services.audio import AudioService

logger = logging.getLogger(__name__)

class Voice(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.audio_service = AudioService()

    @commands.command(name="join")
    async def join(self, ctx: commands.Context):
        """Joins the user's voice channel."""
        if not ctx.author.voice:
            await ctx.send("You are not in a voice channel!")
            return

        channel = ctx.author.voice.channel
        if ctx.voice_client:
            await ctx.voice_client.move_to(channel)
        else:
            await channel.connect()
        
        await ctx.send(f"Joined {channel.name}!")

    @commands.command(name="leave")
    async def leave(self, ctx: commands.Context):
        """Leaves the voice channel."""
        if ctx.voice_client:
            await ctx.voice_client.disconnect()
            await ctx.send("Disconnected!")
        else:
            await ctx.send("I'm not in a voice channel.")

    async def speak(self, guild: disnake.Guild, text: str):
        """Generates and plays audio for the given text."""
        voice_client = guild.voice_client
        if not voice_client or not voice_client.is_connected():
            return

        # Generate Audio
        audio_file = await self.audio_service.generate_audio(text)
        if not audio_file:
            logger.error("Failed to generate audio file")
            return

        # Play Audio
        # Stop current audio if playing (or we could queue, but simple stop is fine for now)
        if voice_client.is_playing():
            voice_client.stop()

        try:
            source = disnake.FFmpegPCMAudio(audio_file)
            voice_client.play(source, after=lambda e: logger.info(f"Finished playing: {e}") if e else None)
        except Exception as e:
            logger.error(f"Failed to play audio: {e}")

def setup(bot: commands.Bot):
    bot.add_cog(Voice(bot))
