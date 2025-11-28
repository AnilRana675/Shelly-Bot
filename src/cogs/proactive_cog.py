import disnake
from disnake.ext import commands, tasks
import logging
import asyncio
from src.services.proactive import ProactiveService
from src.config import PROACTIVE_CHECK_INTERVAL, PROACTIVE_MIN_COOLDOWN

logger = logging.getLogger(__name__)

class ProactiveCog(commands.Cog):
    """Cog for proactive engagement - bot initiates conversations."""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        try:
            self.proactive = ProactiveService()
            logger.info("Proactive Service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Proactive Service: {e}")
            self.proactive = None
    
    async def cog_load(self):
        """Called when cog is loaded."""
        if self.proactive and not self.proactive_check_loop.is_running():
            self.proactive_check_loop.start()
            logger.info("Proactive engagement loop started")
    
    async def cog_unload(self):
        """Called when cog is unloaded."""
        if self.proactive_check_loop.is_running():
            self.proactive_check_loop.cancel()
            logger.info("Proactive engagement loop stopped")
    
    @tasks.loop(seconds=PROACTIVE_CHECK_INTERVAL)
    async def proactive_check_loop(self):
        """Background task that checks channels for proactive engagement opportunities."""
        if not self.proactive:
            return
        
        await self.bot.wait_until_ready()
        
        try:
            # Get all text channels the bot can access
            channels = []
            for guild in self.bot.guilds:
                for channel in guild.text_channels:
                    # Check if bot has permission to send messages
                    permissions = channel.permissions_for(guild.me)
                    if permissions.send_messages and permissions.read_messages:
                        channels.append(channel)
            
            logger.debug(f"Checking {len(channels)} channels for proactive engagement")
            
            # Check each channel
            for channel in channels:
                try:
                    # Check if we should engage
                    should_engage, reason = await self.proactive.should_engage(channel.id)
                    
                    if should_engage and reason:
                        logger.info(f"Proactively engaging in #{channel.name} (reason: {reason})")
                        
                        # Get context for message generation
                        context = await self.proactive.memory.get_channel_context(channel.id)
                        
                        # Generate appropriate message
                        if reason == "silence":
                            message = await self.proactive.get_conversation_starter()
                        else:
                            message = await self.proactive.generate_proactive_message(
                                reason, 
                                channel.id, 
                                context
                            )
                        
                        # Send message
                        await channel.send(message)
                        
                        # Set cooldown to prevent spam
                        await self.proactive.set_cooldown(channel.id, PROACTIVE_MIN_COOLDOWN)
                        
                        logger.info(f"Sent proactive message to #{channel.name}")
                        
                        # Update sentiment in personality service if available
                        chat_cog = self.bot.get_cog("Chat")
                        if chat_cog and chat_cog.llm and chat_cog.llm.personality:
                            # Calculate sentiment for mood update
                            sentiment = await self.proactive.analyze_channel_sentiment(channel.id)
                            await chat_cog.llm.personality.update_mood_from_sentiment(sentiment)
                        
                        # Only engage in one channel per loop iteration
                        break
                        
                except Exception as e:
                    logger.error(f"Error checking channel #{channel.name}: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error in proactive check loop: {e}")
    
    @proactive_check_loop.before_loop
    async def before_proactive_check(self):
        """Wait for bot to be ready before starting loop."""
        await self.bot.wait_until_ready()
        logger.info("Bot ready, proactive check loop will start")
    
    # Manual test commands (optional - for debugging)
    
    @commands.command(name="test_proactive")
    @commands.is_owner()
    async def test_proactive(self, ctx: commands.Context):
        """Test proactive engagement (Owner only)."""
        if not self.proactive:
            await ctx.send("❌ Proactive service not initialized")
            return
        
        await ctx.send("🔍 Checking if proactive engagement should trigger...")
        
        should_engage, reason = await self.proactive.should_engage(ctx.channel.id)
        
        if should_engage:
            await ctx.send(f"✅ Would engage! Reason: **{reason}**")
            
            # Show what message would be sent
            context = await self.proactive.memory.get_channel_context(ctx.channel.id)
            if reason == "silence":
                message = await self.proactive.get_conversation_starter()
            else:
                message = await self.proactive.generate_proactive_message(
                    reason, 
                    ctx.channel.id, 
                    context
                )
            
            await ctx.send(f"📝 Would send: {message}")
        else:
            await ctx.send("❌ No proactive engagement needed right now")
    
    @commands.command(name="force_proactive")
    @commands.is_owner()
    async def force_proactive(self, ctx: commands.Context, reason: str = "silence"):
        """Force proactive engagement (Owner only)."""
        if not self.proactive:
            await ctx.send("❌ Proactive service not initialized")
            return
        
        valid_reasons = ["conflict", "celebration", "sadness", "silence", "question"]
        if reason not in valid_reasons:
            await ctx.send(f"❌ Invalid reason. Use one of: {', '.join(valid_reasons)}")
            return
        
        await ctx.send(f"🤖 Forcing proactive engagement with reason: **{reason}**")
        
        context = await self.proactive.memory.get_channel_context(ctx.channel.id)
        
        if reason == "silence":
            message = await self.proactive.get_conversation_starter()
        else:
            message = await self.proactive.generate_proactive_message(
                reason, 
                ctx.channel.id, 
                context
            )
        
        await ctx.channel.send(message)
        await self.proactive.set_cooldown(ctx.channel.id, PROACTIVE_MIN_COOLDOWN)

def setup(bot: commands.Bot):
    bot.add_cog(ProactiveCog(bot))
