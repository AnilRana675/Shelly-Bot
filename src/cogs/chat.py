import disnake
import os
from disnake.ext import commands
import logging
import time
import random
from src.services.llm import LLMService
from src.config import (
    MAX_EMBED_FIELDS,
    CHANNEL_HISTORY_LIMIT,
    CONTEXT_STATUS_MIN_COOLDOWN,
    CONTEXT_STATUS_PROBABILITY,
    CONTEXT_STATUS_MAX_INTERVAL
)
from src.utils.helpers import map_activity_type

logger = logging.getLogger(__name__)

class Chat(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.last_status_update = 0.0  # Initialize status update tracker
        # Rate limiting: 1 message every 2 seconds per user
        self.cooldown = commands.CooldownMapping.from_cooldown(1, 2.0, commands.BucketType.user)
        try:
            self.llm = LLMService()
            logger.info("LLM Service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize LLM Service: {e}")
            self.llm = None
            
    async def cog_load(self):
        """Called when the cog is loaded."""
        if self.llm:
            await self.llm.initialize_rag()

    @commands.Cog.listener()
    async def on_message(self, message: disnake.Message):
        # Ignore bot's own messages
        if message.author.bot:
            return

        # Ignore commands (starting with !)
        if message.content.startswith("!"):
            return

        # Check Blacklist
        banned_ids = os.getenv("BANNED_USER_IDS", "").split(",")
        if str(message.author.id) in banned_ids:
            logger.info(f"Ignoring message from banned user: {message.author}")
            return

        # If LLM failed to load
        if not self.llm:
            logger.warning("LLM not initialized, ignoring message")
            return
        
        # Rate Limiting
        bucket = self.cooldown.get_bucket(message)
        retry_after = bucket.update_rate_limit()
        if retry_after:
            logger.warning(f"Rate limit hit for user {message.author} (retry after {retry_after:.2f}s)")
            return
        
        # Get allowed channel ID
        allowed_channel_id = self.bot.allowed_channel_id if hasattr(self.bot, 'allowed_channel_id') else 0
        
        # Determine if we should respond
        should_respond = False
        
        if allowed_channel_id and message.channel.id == allowed_channel_id:
            # In allowed channel - respond to everything
            should_respond = True
            logger.info(f"Message in allowed channel from {message.author}: {message.content}")
        elif self.bot.user in message.mentions:
            # In other channels - only respond when mentioned
            should_respond = True
            logger.info(f"Bot mentioned in {message.channel.name} by {message.author}: {message.content}")
        else:
            # Just track for context, don't respond
            logger.debug(f"Tracking message in {message.channel.name} (no response)")
        
        # Always track channel-level conversation memory (even if not responding)
        if self.llm and self.llm.memory:
            try:
                # Extract mentioned user IDs
                mention_ids = [mention.id for mention in message.mentions]
                
                # Add message to channel context
                await self.llm.memory.add_channel_message(
                    channel_id=message.channel.id,
                    user_id=message.author.id,
                    username=message.author.name,
                    content=message.content,
                    mentions=mention_ids
                )
                logger.debug(f"Added message to channel context (mentions: {len(mention_ids)})")
            except Exception as e:
                logger.error(f"Failed to add channel message: {e}")
        
        # If we shouldn't respond, exit here
        if not should_respond:
            return
        
        async with message.channel.typing():
            try:
                response_text, reaction, read_channel_cmd = await self.llm.get_response(message)
                
                # Handle empty responses
                if not response_text and not reaction and not read_channel_cmd:
                    logger.warning("LLM returned empty response for all fields")
                    await message.add_reaction("🤔")
                    return
                
                # 1. Send Text Response FIRST
                if response_text:
                    await self._handle_text_response(message, response_text)

                # 2. Handle Reaction
                if reaction:
                    await self._handle_reaction(message, reaction)

                # 3. Handle Read Channel Command
                if read_channel_cmd:
                    await self._handle_read_channel(message, read_channel_cmd)

                # Voice Integration (only if text was sent)
                if response_text and message.guild and message.guild.voice_client:
                    voice_cog = self.bot.get_cog("Voice")
                    if voice_cog:
                        await voice_cog.speak(message.guild, response_text)
                        
            except Exception as e:
                logger.error(f"Error in chat loop: {e}")
                await message.add_reaction("❌")

    async def _handle_text_response(self, message: disnake.Message, response_text: str):
        """Handles sending the text response and updating status."""
        await message.reply(response_text, mention_author=False)
        
        # --- Context-Aware Status Update ---
        # Update status if enough time has passed or random chance
        now = time.time()
        
        # Check cooldowns and probability
        time_since_last = now - self.last_status_update
        should_update = (
            time_since_last > CONTEXT_STATUS_MIN_COOLDOWN and
            (random.random() < CONTEXT_STATUS_PROBABILITY or
                time_since_last > CONTEXT_STATUS_MAX_INTERVAL)
        )
        
        if should_update:
            try:
                context = f"User: {message.content}\nShelly: {response_text}"
                activity_type, activity_name = await self.llm.generate_status(context=context)
                
                # Use helper function to map activity type
                act_type = map_activity_type(activity_type)
                
                await self.bot.change_presence(activity=disnake.Activity(type=act_type, name=activity_name))
                self.last_status_update = now
                logger.debug(f"Context-aware status update: {activity_type} {activity_name}")
            except Exception as e:
                logger.error(f"Failed to update context status: {e}")

    async def _handle_reaction(self, message: disnake.Message, reaction: str):
        """Handles adding reactions to the message."""
        try:
            # Try standard emoji first
            await message.add_reaction(reaction)
        except Exception:
            # If failed, try finding a custom emoji
            # Remove colons if present (e.g. :peepoHappy: -> peepoHappy)
            clean_name = reaction.strip(":")
            custom_emoji = disnake.utils.get(message.guild.emojis, name=clean_name)
            
            if custom_emoji:
                try:
                    await message.add_reaction(custom_emoji)
                    logger.info(f"Reacted with custom emoji: {custom_emoji}")
                except Exception as e:
                    logger.error(f"Failed to add custom reaction {custom_emoji}: {e}")
            else:
                logger.warning(f"Could not find emoji: {reaction}. Using fallback.")
                try:
                    await message.add_reaction("✨") # Fallback emoji
                except Exception as e:
                    logger.error(f"Failed to add fallback reaction: {e}")

    async def _handle_read_channel(self, message: disnake.Message, read_channel_cmd: str):
        """Handles the READ_CHANNEL command with security checks."""
        logger.info(f"Attempting to read channel: {read_channel_cmd}")
        
        # Try case-insensitive lookup first
        target_channel = disnake.utils.find(lambda c: c.name.lower() == read_channel_cmd.lower(), message.guild.text_channels)
        
        # If failed, try exact match (for special chars where lower() might behave oddly)
        if not target_channel:
                target_channel = disnake.utils.find(lambda c: c.name == read_channel_cmd, message.guild.text_channels)

        if target_channel:
            # SECURITY CHECK: Does the requesting user have permission?
            user_perms = target_channel.permissions_for(message.author)
            if not user_perms.read_messages:
                logger.warning(f"User {message.author} tried to read private channel #{target_channel.name}")
                await message.channel.send(f"⛔ Nice try! You don't have permission to view #{target_channel.name}.")
                return

            logger.info(f"Found channel: {target_channel.name} (ID: {target_channel.id})")
            try:
                history = await target_channel.history(limit=CHANNEL_HISTORY_LIMIT).flatten()
                
                embed = disnake.Embed(
                    title=f"📂 Reading #{target_channel.name}",
                    description=f"Last {min(len(history), CHANNEL_HISTORY_LIMIT)} messages from <#{target_channel.id}>",
                    color=disnake.Color.green()
                )
                
                for i, m in enumerate(reversed(history)):
                    # Respect Discord's embed field limit
                    if i >= MAX_EMBED_FIELDS:
                        embed.set_footer(text=f"Showing {MAX_EMBED_FIELDS} of {len(history)} messages")
                        break
                        
                    content = m.content[:100] + "..." if len(m.content) > 100 else m.content
                    if not content and m.attachments:
                        content = "[Attachment]"
                    embed.add_field(name=m.author.display_name, value=content or "[No Content]", inline=False)
                    
                await message.channel.send(embed=embed)
            except Exception as e:
                logger.error(f"Failed to read history: {e}")
                await message.channel.send(f"❌ I found #{target_channel.name}, but I can't read it! (Permission Error?)")
        else:
            logger.warning(f"Channel not found: {read_channel_cmd}")
            # Debug: List available channels
            available = [c.name for c in message.guild.text_channels]
            logger.info(f"Available channels: {available}")
            await message.channel.send(f"❌ Could not find channel: `#{read_channel_cmd}`")
    
    async def cleanup(self):
        """Cleanup database connections on shutdown."""
        if self.llm and self.llm.memory:
            try:
                logger.info("Closing database connections...")
                # Close MongoDB
                if hasattr(self.llm.memory, 'mongo_client'):
                    self.llm.memory.mongo_client.close()
                    logger.info("MongoDB connection closed")
                
                # Close Redis via Manager
                from src.services.redis_manager import RedisManager
                await RedisManager.close()

            except Exception as e:
                logger.error(f"Error during cleanup: {e}")

def setup(bot: commands.Bot):
    bot.add_cog(Chat(bot))
