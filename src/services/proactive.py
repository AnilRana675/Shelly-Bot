import os
import logging
import time
import random
from typing import Optional, Tuple, List, Dict, Any
import redis.asyncio as redis
from src.services.memory import MemoryService
from src.config import (
    PROACTIVE_CONFLICT_THRESHOLD,
    PROACTIVE_CELEBRATION_THRESHOLD,
    PROACTIVE_SADNESS_THRESHOLD,
    PROACTIVE_SILENCE_THRESHOLD
)
import google.generativeai as genai

logger = logging.getLogger(__name__)

class ProactiveService:
    """Manages proactive engagement - bot initiates conversations when appropriate."""
    
    # Import thresholds from config
    CONFLICT_THRESHOLD = PROACTIVE_CONFLICT_THRESHOLD
    CELEBRATION_THRESHOLD = PROACTIVE_CELEBRATION_THRESHOLD
    SADNESS_THRESHOLD = PROACTIVE_SADNESS_THRESHOLD
    SILENCE_THRESHOLD = PROACTIVE_SILENCE_THRESHOLD
    
    def __init__(self):
        """Initialize proactive engagement service."""
        # Redis for cooldowns
        # Redis for cooldowns
        from src.services.redis_manager import RedisManager
        self.redis = RedisManager.get_client()
        logger.info("Proactive Service connected to Redis")
        
        # Memory service for conversation analysis
        try:
            self.memory = MemoryService()
            logger.info("Proactive Service initialized Memory")
        except Exception as e:
            logger.error(f"Failed to initialize Memory: {e}")
            self.memory = None
        
        # Gemini for sentiment analysis and message generation
        self.api_key = os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            logger.error("GOOGLE_API_KEY not found")
            raise ValueError("GOOGLE_API_KEY not found")
        
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel(model_name="gemini-2.5-flash")
    
    async def analyze_channel_sentiment(self, channel_id: int, lookback: int = 10) -> float:
        """
        Analyze sentiment of recent channel messages.
        
        Args:
            channel_id: Channel to analyze
            lookback: Number of messages to analyze
        
        Returns:
            Sentiment score: -1.0 (very negative) to 1.0 (very positive)
        """
        if not self.memory:
            return 0.0
        
        try:
            # Get recent channel context
            context = await self.memory.get_channel_context(channel_id, lookback)
            
            if not context or len(context) == 0:
                return 0.0  # No messages to analyze
            
            # Build conversation text
            conversation_text = "\n".join([
                f"{msg['username']}: {msg['content']}"
                for msg in context
            ])
            
            # Ask Gemini to analyze sentiment
            prompt = f"""Analyze the sentiment of this Discord conversation.
            
Conversation:
{conversation_text}

Rate the overall sentiment from -1.0 (very negative/conflict) to 1.0 (very positive/celebration).
Consider:
- -1.0 to -0.7: Serious conflict, argument, anger
- -0.7 to -0.3: Negativity, frustration, complaints
- -0.3 to 0.3: Neutral
- 0.3 to 0.7: Positive, friendly
- 0.7 to 1.0: Very positive, celebration, excitement

Respond ONLY with a number between -1.0 and 1.0, nothing else.
Example: 0.5"""
            
            response = await self.model.generate_content_async(prompt)
            sentiment_text = response.text.strip()
            
            # Parse sentiment score
            try:
                sentiment = float(sentiment_text)
                # Clamp to valid range
                sentiment = max(-1.0, min(1.0, sentiment))
                logger.info(f"Channel {channel_id} sentiment: {sentiment}")
                return sentiment
            except ValueError:
                logger.warning(f"Failed to parse sentiment: {sentiment_text}")
                return 0.0
                
        except Exception as e:
            logger.error(f"Failed to analyze sentiment: {e}")
            return 0.0
    
    async def should_engage(self, channel_id: int) -> Tuple[bool, Optional[str]]:
        """
        Determine if bot should proactively engage in a channel.
        
        Returns:
            Tuple of (should_engage: bool, reason: str)
        """
        # Check cooldown first
        cooldown_key = f"proactive:cooldown:{channel_id}"
        if await self.redis.exists(cooldown_key):
            logger.debug(f"Channel {channel_id} on cooldown")
            return False, None
        
        # Get recent context
        if not self.memory:
            return False, None
        
        context = await self.memory.get_channel_context(channel_id, lookback=15)
        
        if not context or len(context) == 0:
            logger.debug(f"No context for channel {channel_id}")
            return False, None
        
        # Check last message timestamp for silence detection
        last_message_time = context[-1]["timestamp"] if context else time.time()
        time_since_last = time.time() - last_message_time
        
        if time_since_last > self.SILENCE_THRESHOLD:
            logger.info(f"Channel {channel_id} silent for {time_since_last/3600:.1f} hours")
            return True, "silence"
        
        # Analyze sentiment
        sentiment = await self.analyze_channel_sentiment(channel_id)
        
        # High conflict detected
        if sentiment <= self.CONFLICT_THRESHOLD:
            logger.info(f"Conflict detected in channel {channel_id}: {sentiment}")
            return True, "conflict"
        
        # Celebration detected
        if sentiment >= self.CELEBRATION_THRESHOLD:
            logger.info(f"Celebration detected in channel {channel_id}: {sentiment}")
            return True, "celebration"
        
        # Sadness detected
        if self.SADNESS_THRESHOLD <= sentiment < -0.3:
            logger.info(f"Sadness detected in channel {channel_id}: {sentiment}")
            return True, "sadness"
        
        # Check for unanswered questions (simple heuristic)
        recent_messages = context[-5:] if len(context) >= 5 else context
        for msg in recent_messages:
            if "?" in msg["content"] and len(msg["content"]) > 10:
                logger.info(f"Unanswered question in channel {channel_id}")
                return True, "question"
        
        return False, None
    
    async def generate_proactive_message(
        self, 
        reason: str, 
        channel_id: int,
        context: List[Dict[str, Any]]
    ) -> str:
        """
        Generate appropriate proactive message based on reason.
        
        Args:
            reason: Why bot is engaging (conflict, celebration, silence, etc.)
            channel_id: Channel ID
            context: Recent conversation context
        
        Returns:
            Message to send
        """
        # Build context text
        conversation_text = "\n".join([
            f"{msg['username']}: {msg['content']}"
            for msg in context[-10:]  # Last 10 messages
        ])
        
        prompts = {
            "conflict": f"""You are Shelly, a friendly Discord bot. You've detected some conflict or tension in the conversation below.

Recent conversation:
{conversation_text}

Your goal: Gently mediate and diffuse the situation. Be calming, empathetic, and suggest taking a break or changing topics if needed.

Keep it SHORT (1-2 sentences). Be natural and friendly 💙

Your message:""",
            
            "celebration": f"""You are Shelly, a friendly Discord bot. You've detected celebration and excitement in the conversation below!

Recent conversation:
{conversation_text}

Your goal: Join the excitement! Celebrate with them!

Keep it SHORT (1-2 sentences). Match their energy! Use emojis! 🎉

Your message:""",
            
            "sadness": f"""You are Shelly, a friendly Discord bot. You've detected sadness or negativity in the conversation below.

Recent conversation:
{conversation_text}

Your goal: Offer comfort and support. Be gentle and understanding.

Keep it SHORT (1-2 sentences). Be empathetic 💙🤗

Your message:""",
            
            "silence": """You are Shelly, a friendly Discord bot. The channel has been silent for over 2 hours!

Your goal: Start a fun, light conversation. Ask an interesting question or share something fun.

Keep it SHORT (1-2 sentences). Be engaging and friendly!

Your message:""",
            
            "question": f"""You are Shelly, a friendly Discord bot. You noticed an unanswered question in the conversation below.

Recent conversation:
{conversation_text}

Your goal: Try to helpfully answer the question, or at least acknowledge it.

Keep it SHORT (1-2 sentences). Be helpful!

Your message:"""
        }
        
        prompt = prompts.get(reason, prompts["silence"])
        
        try:
            response = await self.model.generate_content_async(prompt)
            message = response.text.strip()
            logger.info(f"Generated proactive message for {reason}: {message[:50]}...")
            return message
        except Exception as e:
            logger.error(f"Failed to generate proactive message: {e}")
            return "Hey everyone! 👋"  # Fallback
    
    async def get_conversation_starter(self) -> str:
        """Generate a random conversation starter."""
        starters = [
            "What's everyone up to today? 😊",
            "Anyone discovered something cool lately? 🌟",
            "How's everyone doing? 👋",
            "What are you all passionate about today? 🎨",
            "Anyone want to share something interesting? 🤔",
            "What's on your mind? 💭",
            "Let's chat! What's new with everyone? ✨",
            "Anyone have fun plans? 🎮",
        ]
        return random.choice(starters)
    
    async def set_cooldown(self, channel_id: int, duration: int = 1800) -> None:
        """
        Set cooldown for a channel to prevent spam.
        
        Args:
            channel_id: Channel ID
            duration: Cooldown duration in seconds (default 30 minutes)
        """
        cooldown_key = f"proactive:cooldown:{channel_id}"
        await self.redis.setex(cooldown_key, duration, "1")
        logger.debug(f"Set cooldown for channel {channel_id}: {duration}s")
    
    async def cleanup(self) -> None:
        """Cleanup resources on shutdown."""
        try:
            if hasattr(self, 'redis'):
                await self.redis.close()
                logger.info("Proactive Service Redis connection closed")
            if hasattr(self, 'memory') and self.memory:
                # Memory service will be cleaned up by main cleanup
                pass
        except Exception as e:
            logger.error(f"Error during proactive service cleanup: {e}")
