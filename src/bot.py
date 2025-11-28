import os
import disnake
from disnake.ext import commands, tasks
import logging
from src.config import STATUS_UPDATE_INTERVAL
from src.utils.helpers import map_activity_type

logger = logging.getLogger(__name__)

class ShellyBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned_or("!"),
            intents=disnake.Intents.all(),
            help_command=None,
        )
        self.allowed_channel_id = int(os.getenv("ALLOWED_CHANNEL_ID", 0))

    async def on_ready(self) -> None:
        logger.info(f"Logged in as {self.user} (ID: {self.user.id})")
        logger.info(f"Connected to {len(self.guilds)} guilds")
        
        # Start status loop if not running
        if not self.update_status.is_running():
            self.update_status.start()

    @tasks.loop(seconds=STATUS_UPDATE_INTERVAL)
    async def update_status(self):
        """Updates the bot's status periodically."""
        # Wait until bot is ready
        await self.wait_until_ready()
        
        # Get Chat Cog to access LLM
        chat_cog = self.get_cog("Chat")
        if chat_cog and chat_cog.llm:
            try:
                activity_type, activity_name = await chat_cog.llm.generate_status()
                
                # Use helper function to map activity type
                act_type = map_activity_type(activity_type)
                
                await self.change_presence(activity=disnake.Activity(type=act_type, name=activity_name))
                logger.info(f"Updated status: {activity_type} {activity_name}")
            except Exception as e:
                logger.error(f"Failed to update status: {e}")

    async def on_message(self, message: disnake.Message) -> None:
        if message.author.bot:
            return
        
        # Let all messages through - the Chat cog will decide whether to respond
        await self.process_commands(message)

    def load_extensions(self) -> None:
        for filename in os.listdir("./src/cogs"):
            if filename.endswith(".py"):
                try:
                    self.load_extension(f"src.cogs.{filename[:-3]}")
                    logger.info(f"Loaded extension: {filename}")
                except Exception as e:
                    logger.error(f"Failed to load extension {filename}: {e}")
    
    async def close(self) -> None:
        """Cleanup on bot shutdown."""
        logger.info("Shutting down bot...")
        
        # Cancel status update task
        if self.update_status.is_running():
            self.update_status.cancel()
            logger.info("Cancelled status update task")
        
        # Close cog connections
        for cog in self.cogs.values():
            if hasattr(cog, 'cleanup'):
                try:
                    await cog.cleanup()
                    logger.info(f"Cleaned up cog: {cog.__class__.__name__}")
                except Exception as e:
                    logger.error(f"Failed to cleanup cog {cog.__class__.__name__}: {e}")
        
        await super().close()
        logger.info("Bot shutdown complete.")

    async def on_command_error(self, ctx: commands.Context, error: Exception) -> None:
        """Global error handler."""
        if isinstance(error, commands.CommandNotFound):
            return # Ignore unknown commands
        
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ You don't have permission to do that!", delete_after=5)
            return
        
        if isinstance(error, commands.BotMissingPermissions):
            missing = ', '.join(error.missing_permissions)
            await ctx.send(f"❌ I need the following permissions: {missing}", delete_after=10)
            return

        if isinstance(error, commands.NotOwner):
            await ctx.send("❌ Only the bot owner can use this command.", delete_after=5)
            return
        
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"⏳ This command is on cooldown. Try again in {error.retry_after:.1f}s", delete_after=5)
            return
        
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ Missing required argument: `{error.param.name}`", delete_after=5)
            return
        
        if isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ Invalid argument provided. Please check your input.", delete_after=5)
            return

        # Log the full error
        logger.error(f"Unhandled exception: {error}", exc_info=error)
        
        # Notify user of generic error
        try:
            await ctx.send(f"💥 **Ouch!** I tripped over a wire.\nError: `{str(error)}`")
        except:
            pass
