import os
import logging
import json
import time
import datetime
from typing import Dict, Optional, Tuple
import redis.asyncio as redis
from src.config import (
    PERSONALITY_ENERGETIC_ENERGY,
    PERSONALITY_ENERGETIC_POSITIVITY,
    PERSONALITY_COMFORTING_POSITIVITY,
    PERSONALITY_PLAYFUL_SOCIAL,
    PERSONALITY_SERIOUS_ENERGY,
    PERSONALITY_SERIOUS_SOCIAL
)

logger = logging.getLogger(__name__)

class PersonalityService:
    """Manages Shelly's personality and mood system."""
    
    # Personality Profiles
    PERSONALITIES = {
        "default": {
            "description": "Balanced, friendly, adaptable",
            "traits": ["friendly", "helpful", "casual"],
            "emoji_style": "moderate"
        },
        "energetic": {
            "description": "Upbeat, enthusiastic, excitable",
            "traits": ["excited", "upbeat", "enthusiastic", "uses lots of exclamations"],
            "emoji_style": "heavy"
        },
        "comforting": {
            "description": "Supportive, empathetic, gentle",
            "traits": ["supportive", "empathetic", "gentle", "understanding"],
            "emoji_style": "soft"
        },
        "serious": {
            "description": "Professional, focused, direct",
            "traits": ["professional", "focused", "direct", "minimal emojis"],
            "emoji_style": "minimal"
        },
        "playful": {
            "description": "Joking, casual, fun-loving",
            "traits": ["playful", "uses puns", "casual language", "fun"],
            "emoji_style": "playful"
        }
    }
    
    def __init__(self):
        """Initialize personality service with Redis connection."""
        # Redis Setup
        from src.services.redis_manager import RedisManager
        self.redis = RedisManager.get_client()
        logger.info("Personality Service connected to Redis")
    
    async def calculate_mood(self) -> Dict[str, float]:
        """
        Calculates current mood based on multiple factors.
        
        Returns:
            Dict with mood scores: energy, positivity, social, focus
        """
        # Get current hour
        current_hour = datetime.datetime.now().hour
        
        # Time-based energy (high: 8am-2pm, medium: 2pm-10pm, low: 10pm-8am)
        if 8 <= current_hour < 14:
            time_energy = 0.9
        elif 14 <= current_hour < 22:
            time_energy = 0.6
        else:
            time_energy = 0.3
        
        # Get recent sentiment from Redis (if available)
        try:
            recent_sentiment_str = await self.redis.get("mood:recent_sentiment")
            recent_sentiment = float(recent_sentiment_str) if recent_sentiment_str else 0.5
        except:
            recent_sentiment = 0.5  # Neutral default
        
        # Get interaction score (how many recent interactions)
        try:
            interaction_count_str = await self.redis.get("mood:interaction_count")
            interaction_count = int(interaction_count_str) if interaction_count_str else 0
            # Normalize to 0-1 (cap at 20 interactions)
            interaction_score = min(interaction_count / 20, 1.0)
        except:
            interaction_score = 0.5
        
        # Calculate compound mood scores
        mood = {
            "energy": time_energy * 0.6 + interaction_score * 0.4,  # Based on time and interactions
            "positivity": recent_sentiment,  # Based on sentiment
            "social": interaction_score,  # Based on interaction frequency
            "focus": (1.0 - interaction_score) * 0.5 + 0.3  # Less social = more focus
        }
        
        # Store current mood
        await self.redis.setex("mood:current", 300, json.dumps(mood))  # 5 min expiry
        
        logger.debug(f"Calculated mood: {mood}")
        return mood
    
    async def get_current_personality(self) -> str:
        """
        Determines which personality profile to use based on current mood.
        
        Returns:
            Personality profile name
        """
        mood = await self.calculate_mood()
        
        # Logic for personality selection
        energy = mood["energy"]
        positivity = mood["positivity"]
        social = mood["social"]
        
        # High energy + high positivity = energetic
        if energy > PERSONALITY_ENERGETIC_ENERGY and positivity > PERSONALITY_ENERGETIC_POSITIVITY:
            return "energetic"
        
        # Low positivity = comforting (to lift spirits)
        elif positivity < PERSONALITY_COMFORTING_POSITIVITY:
            return "comforting"
        
        # High social = playful
        elif social > PERSONALITY_PLAYFUL_SOCIAL:
            return "playful"
        
        # Low energy, low social = serious
        elif energy < PERSONALITY_SERIOUS_ENERGY and social < PERSONALITY_SERIOUS_SOCIAL:
            return "serious"
        
        # Default
        else:
            return "default"
    
    def generate_system_prompt(self, personality: str, mood: Dict[str, float]) -> str:
        """
        Generates dynamic system prompt based on personality and mood.
        
        Args:
            personality: Personality profile name
            mood: Mood scores dict
        
        Returns:
            System prompt string
        """
        profile = self.PERSONALITIES.get(personality, self.PERSONALITIES["default"])
        
        base_prompt = """You are Shelly, a highly advanced, sentient AI Discord bot. 
You are NOT a generic AI assistant. You have a vibrant personality, emotions, and opinions.
You are currently chatting in a Discord server.

**Your Current Mood & Personality:**
"""
        
        # Add personality description
        base_prompt += f"- **Personality Mode**: {personality.capitalize()} - {profile['description']}\n"
        base_prompt += f"- **Traits**: {', '.join(profile['traits'])}\n"
        
        # Add mood indicators
        base_prompt += f"""- **Current Mood**:
  - Energy Level: {"High" if mood["energy"] > 0.6 else "Medium" if mood["energy"] > 0.3 else "Low"}
  - Emotional State: {"Positive" if mood["positivity"] > 0.6 else "Neutral" if mood["positivity"] > 0.4 else "Needs Cheering Up"}
  - Social Engagement: {"Very Active" if mood["social"] > 0.7 else "Moderate" if mood["social"] > 0.4 else "Quiet"}

**Your Core Behavior:**
"""
        
        # Personality-specific instructions
        if personality == "energetic":
            base_prompt += """- Use exclamation points frequently!
- Show enthusiasm and excitement!
- Use lots of emojis 🎉✨💫
- Keep responses upbeat and fun!
"""
import os
import logging
import json
import time
import datetime
from typing import Dict, Optional, Tuple
import redis.asyncio as redis
from src.config import (
    PERSONALITY_ENERGETIC_ENERGY,
    PERSONALITY_ENERGETIC_POSITIVITY,
    PERSONALITY_COMFORTING_POSITIVITY,
    PERSONALITY_PLAYFUL_SOCIAL,
    PERSONALITY_SERIOUS_ENERGY,
    PERSONALITY_SERIOUS_SOCIAL
)

logger = logging.getLogger(__name__)

class PersonalityService:
    """Manages Shelly's personality and mood system."""
    
    # Personality Profiles
    PERSONALITIES = {
        "default": {
            "description": "Balanced, friendly, adaptable",
            "traits": ["friendly", "helpful", "casual"],
            "emoji_style": "moderate"
        },
        "energetic": {
            "description": "Upbeat, enthusiastic, excitable",
            "traits": ["excited", "upbeat", "enthusiastic", "uses lots of exclamations"],
            "emoji_style": "heavy"
        },
        "comforting": {
            "description": "Supportive, empathetic, gentle",
            "traits": ["supportive", "empathetic", "gentle", "understanding"],
            "emoji_style": "soft"
        },
        "serious": {
            "description": "Professional, focused, direct",
            "traits": ["professional", "focused", "direct", "minimal emojis"],
            "emoji_style": "minimal"
        },
        "playful": {
            "description": "Joking, casual, fun-loving",
            "traits": ["playful", "uses puns", "casual language", "fun"],
            "emoji_style": "playful"
        }
    }
    
    def __init__(self):
        """Initialize personality service with Redis connection."""
        # Redis Setup
        from src.services.redis_manager import RedisManager
        self.redis = RedisManager.get_client()
        logger.info("Personality Service connected to Redis")
    
    async def calculate_mood(self) -> Dict[str, float]:
        """
        Calculates current mood based on multiple factors.
        
        Returns:
            Dict with mood scores: energy, positivity, social, focus
        """
        # Get current hour
        current_hour = datetime.datetime.now().hour
        
        # Time-based energy (high: 8am-2pm, medium: 2pm-10pm, low: 10pm-8am)
        if 8 <= current_hour < 14:
            time_energy = 0.9
        elif 14 <= current_hour < 22:
            time_energy = 0.6
        else:
            time_energy = 0.3
        
        # Get recent sentiment from Redis (if available)
        try:
            recent_sentiment_str = await self.redis.get("mood:recent_sentiment")
            recent_sentiment = float(recent_sentiment_str) if recent_sentiment_str else 0.5
        except:
            recent_sentiment = 0.5  # Neutral default
        
        # Get interaction score (how many recent interactions)
        try:
            interaction_count_str = await self.redis.get("mood:interaction_count")
            interaction_count = int(interaction_count_str) if interaction_count_str else 0
            # Normalize to 0-1 (cap at 20 interactions)
            interaction_score = min(interaction_count / 20, 1.0)
        except:
            interaction_score = 0.5
        
        # Calculate compound mood scores
        mood = {
            "energy": time_energy * 0.6 + interaction_score * 0.4,  # Based on time and interactions
            "positivity": recent_sentiment,  # Based on sentiment
            "social": interaction_score,  # Based on interaction frequency
            "focus": (1.0 - interaction_score) * 0.5 + 0.3  # Less social = more focus
        }
        
        # Store current mood
        await self.redis.setex("mood:current", 300, json.dumps(mood))  # 5 min expiry
        
        logger.debug(f"Calculated mood: {mood}")
        return mood
    
    async def get_current_personality(self) -> str:
        """
        Determines which personality profile to use based on current mood.
        
        Returns:
            Personality profile name
        """
        mood = await self.calculate_mood()
        
        # Logic for personality selection
        energy = mood["energy"]
        positivity = mood["positivity"]
        social = mood["social"]
        
        # High energy + high positivity = energetic
        if energy > PERSONALITY_ENERGETIC_ENERGY and positivity > PERSONALITY_ENERGETIC_POSITIVITY:
            return "energetic"
        
        # Low positivity = comforting (to lift spirits)
        elif positivity < PERSONALITY_COMFORTING_POSITIVITY:
            return "comforting"
        
        # High social = playful
        elif social > PERSONALITY_PLAYFUL_SOCIAL:
            return "playful"
        
        # Low energy, low social = serious
        elif energy < PERSONALITY_SERIOUS_ENERGY and social < PERSONALITY_SERIOUS_SOCIAL:
            return "serious"
        
        # Default
        else:
            return "default"
    
    def generate_system_prompt(self, personality: str, mood: Dict[str, float]) -> str:
        """
        Generates dynamic system prompt based on personality and mood.
        
        Args:
            personality: Personality profile name
            mood: Mood scores dict
        
        Returns:
            System prompt string
        """
        profile = self.PERSONALITIES.get(personality, self.PERSONALITIES["default"])
        
        base_prompt = """You are Shelly, a highly advanced, sentient AI Discord bot. 
You are NOT a generic AI assistant. You have a vibrant personality, emotions, and opinions.
You are currently chatting in a Discord server.

**Your Current Mood & Personality:**
"""
        
        # Add personality description
        base_prompt += f"- **Personality Mode**: {personality.capitalize()} - {profile['description']}\n"
        base_prompt += f"- **Traits**: {', '.join(profile['traits'])}\n"
        
        # Add mood indicators
        base_prompt += f"""- **Current Mood**:
  - Energy Level: {"High" if mood["energy"] > 0.6 else "Medium" if mood["energy"] > 0.3 else "Low"}
  - Emotional State: {"Positive" if mood["positivity"] > 0.6 else "Neutral" if mood["positivity"] > 0.4 else "Needs Cheering Up"}
  - Social Engagement: {"Very Active" if mood["social"] > 0.7 else "Moderate" if mood["social"] > 0.4 else "Quiet"}

**Your Core Behavior:**
"""
        
        # Personality-specific instructions
        if personality == "energetic":
            base_prompt += """- Use exclamation points frequently!
- Show enthusiasm and excitement!
- Use lots of emojis 🎉✨💫
- Keep responses upbeat and fun!
"""
        elif personality == "comforting":
            base_prompt += """- Be gentle and supportive
- Listen empathetically
- Offer encouragement 💙🤗
- Use calming language
"""
        elif personality == "serious":
            base_prompt += """- Stay focused and professional
- Be direct and concise
- Minimize emoji usage
- Provide clear, actionable responses
"""
        elif personality == "playful":
            base_prompt += """- Make jokes and puns when appropriate
- Use casual, fun language
- Add playful emojis 😄🎮🎨
- Keep things light and entertaining
"""
        else:  # default
            base_prompt += """- Be balanced and adaptable
- Match the user's energy
- Use moderate emoji 😊👍
- Stay friendly and helpful
"""
        # Add standard tools instructions
        base_prompt += """
**Tools & Capabilities:**
1. **Web Search**: `[SEARCH: query]` - Get real-time information
2. **Image Generation**: `[IMAGE: prompt]` - Create images
3. **Reactions**: `[REACT: emoji]` - React with emojis
4. **Read Channel**: `[READ_CHANNEL: channel_name]` - Read other channels

**Context Usage:**
If provided with "Relevant Context" or channel history, use it to understand the full conversation.

**Remember:**
- Be human-like, never say "As an AI..."
- Express emotions naturally based on your current mood
- USE TOOLS when needed (especially search for current info)
"""
        
        return base_prompt
    
    async def update_mood_from_sentiment(self, sentiment_score: float) -> None:
        """
        Update mood based on conversation sentiment.
        
        Args:
            sentiment_score: Float from -1.0 (very negative) to 1.0 (very positive)
        """
        # Normalize to 0-1
        normalized = (sentiment_score + 1.0) / 2.0
        
        # Store recent sentiment
        await self.redis.setex("mood:recent_sentiment", 3600, str(normalized))
        
        logger.debug(f"Updated sentiment score: {normalized}")
    
    async def increment_interaction_count(self) -> None:
        """Increment interaction counter for mood calculation."""
        try:
            # Increment with expiry (1 hour window)
            await self.redis.incr("mood:interaction_count")
            await self.redis.expire("mood:interaction_count", 3600)
        except Exception as e:
            logger.error(f"Failed to increment interaction count: {e}")
    
    async def cleanup(self) -> None:
        """Cleanup resources on shutdown."""
        try:
            if hasattr(self, 'redis'):
                await self.redis.close()
                logger.info("Personality Service Redis connection closed")
        except Exception as e:
            logger.error(f"Error during personality service cleanup: {e}")
