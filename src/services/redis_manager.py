import os
import logging
import redis.asyncio as redis
from typing import Optional

logger = logging.getLogger(__name__)

class RedisManager:
    """Singleton manager for Redis connections."""
    _instance = None
    _client: Optional[redis.Redis] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RedisManager, cls).__new__(cls)
        return cls._instance

    @classmethod
    def get_client(cls) -> redis.Redis:
        """Get or create the Redis client instance."""
        if cls._client is None:
            redis_url = os.getenv("REDIS_URL")
            if not redis_url:
                logger.error("REDIS_URL not found in .env")
                raise ValueError("REDIS_URL not found")
            
            try:
                # Create client with decode_responses=True for string handling
                cls._client = redis.from_url(redis_url, decode_responses=True)
                logger.info("Redis Manager: New connection established")
            except Exception as e:
                logger.error(f"Redis Manager: Failed to connect: {e}")
                raise

        return cls._client

    @classmethod
    async def close(cls):
        """Close the Redis connection."""
        if cls._client:
            try:
                await cls._client.close()
                cls._client = None
                logger.info("Redis Manager: Connection closed")
            except Exception as e:
                logger.error(f"Redis Manager: Error closing connection: {e}")
