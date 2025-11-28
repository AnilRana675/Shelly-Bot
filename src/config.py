"""
Configuration settings for the Discord bot.
Stores hardcoded values and provides centralized configuration management.
"""
import os

# Image Generation Settings
IMAGE_GENERATION_TIMEOUT = int(os.getenv("IMAGE_GEN_TIMEOUT", "30"))

# Memory Settings
MEMORY_WINDOW_SIZE = int(os.getenv("MEMORY_WINDOW", "20"))
REDIS_EXPIRY = int(os.getenv("REDIS_EXPIRY", "3600"))  # 1 hour

# Chat Session Settings
CHAT_SESSION_MAX_SIZE = int(os.getenv("CHAT_SESSION_MAX_SIZE", "1000"))
CHAT_SESSION_TTL = int(os.getenv("CHAT_SESSION_TTL", "3600"))  # 1 hour

# Discord Settings
MAX_EMBED_FIELDS = 25  # Discord limit
CHANNEL_HISTORY_LIMIT = int(os.getenv("CHANNEL_HISTORY_LIMIT", "10"))

# RAG Settings
RAG_RETRIEVE_K = int(os.getenv("RAG_RETRIEVE_K", "3"))  # Number of context chunks to retrieve

# Retry Settings
API_RETRY_ATTEMPTS = int(os.getenv("API_RETRY_ATTEMPTS", "3"))
API_RETRY_BASE_DELAY = int(os.getenv("API_RETRY_BASE_DELAY", "1"))  # seconds

# Web Search Settings
WEB_SEARCH_MAX_RESULTS = int(os.getenv("WEB_SEARCH_MAX_RESULTS", "3"))
WEB_SEARCH_TIMEOUT = int(os.getenv("WEB_SEARCH_TIMEOUT", "10"))  # seconds

# Status Settings
STATUS_UPDATE_INTERVAL = int(os.getenv("STATUS_UPDATE_INTERVAL", "1800"))  # 30 minutes

# Context-Aware Status Settings
CONTEXT_STATUS_MIN_COOLDOWN = int(os.getenv("CONTEXT_STATUS_MIN_COOLDOWN", "60"))  # 1 minute
CONTEXT_STATUS_PROBABILITY = float(os.getenv("CONTEXT_STATUS_PROBABILITY", "0.1"))  # 10% chance
CONTEXT_STATUS_MAX_INTERVAL = int(os.getenv("CONTEXT_STATUS_MAX_INTERVAL", "600"))  # 10 minutes

# Multi-User Conversation Memory Settings
CHANNEL_CONTEXT_SIZE = int(os.getenv("CHANNEL_CONTEXT_SIZE", "20"))  # Messages to include for context
RELATIONSHIP_DECAY_DAYS = int(os.getenv("RELATIONSHIP_DECAY_DAYS", "30"))  # Relationship score decay

# Personality System Settings
MOOD_UPDATE_INTERVAL = int(os.getenv("MOOD_UPDATE_INTERVAL", "300"))  # 5 minutes
SENTIMENT_WEIGHT = float(os.getenv("SENTIMENT_WEIGHT", "0.3"))  # How much sentiment affects mood
TIME_WEIGHT = float(os.getenv("TIME_WEIGHT", "0.4"))  # How much time of day affects mood
INTERACTION_WEIGHT = float(os.getenv("INTERACTION_WEIGHT", "0.3"))  # How much user interaction affects mood

# Proactive Engagement Settings
PROACTIVE_CHECK_INTERVAL = int(os.getenv("PROACTIVE_CHECK_INTERVAL", "300"))  # 5 minutes
PROACTIVE_MIN_COOLDOWN = int(os.getenv("PROACTIVE_MIN_COOLDOWN", "1800"))  # 30 minutes
SILENCE_THRESHOLD = int(os.getenv("SILENCE_THRESHOLD", "7200"))  # 2 hours
CONFLICT_THRESHOLD = float(os.getenv("CONFLICT_THRESHOLD", "-0.7"))  # Sentiment score
CELEBRATION_THRESHOLD = float(os.getenv("CELEBRATION_THRESHOLD", "0.8"))  # Sentiment score

# Analytics Settings
ANALYTICS_CACHE_TTL = int(os.getenv("ANALYTICS_CACHE_TTL", "900"))  # 15 minutes
ANALYTICS_DEFAULT_DAYS = int(os.getenv("ANALYTICS_DEFAULT_DAYS", "7"))  # Default analysis period
TOPIC_MIN_FREQUENCY = int(os.getenv("TOPIC_MIN_FREQUENCY", "3"))  # Minimum mentions for topic

# Proactive Engagement Thresholds (from proactive.py - now centralized)
PROACTIVE_CONFLICT_THRESHOLD = float(os.getenv("PROACTIVE_CONFLICT_THRESHOLD", "-0.7"))
PROACTIVE_CELEBRATION_THRESHOLD = float(os.getenv("PROACTIVE_CELEBRATION_THRESHOLD", "0.8"))
PROACTIVE_SADNESS_THRESHOLD = float(os.getenv("PROACTIVE_SADNESS_THRESHOLD", "-0.5"))
PROACTIVE_SILENCE_THRESHOLD = int(os.getenv("PROACTIVE_SILENCE_THRESHOLD", "7200"))  # 2 hours

# Personality System Thresholds
PERSONALITY_ENERGETIC_ENERGY = float(os.getenv("PERSONALITY_ENERGETIC_ENERGY", "0.7"))
PERSONALITY_ENERGETIC_POSITIVITY = float(os.getenv("PERSONALITY_ENERGETIC_POSITIVITY", "0.6"))
PERSONALITY_COMFORTING_POSITIVITY = float(os.getenv("PERSONALITY_COMFORTING_POSITIVITY", "0.4"))
PERSONALITY_PLAYFUL_SOCIAL = float(os.getenv("PERSONALITY_PLAYFUL_SOCIAL", "0.7"))
PERSONALITY_SERIOUS_ENERGY = float(os.getenv("PERSONALITY_SERIOUS_ENERGY", "0.4"))
PERSONALITY_SERIOUS_SOCIAL = float(os.getenv("PERSONALITY_SERIOUS_SOCIAL", "0.4"))
