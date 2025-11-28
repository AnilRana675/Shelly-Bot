import os
import logging
import json
import time
from typing import List, Dict, Any, Optional
from motor.motor_asyncio import AsyncIOMotorClient
import redis.asyncio as redis
from src.config import MEMORY_WINDOW_SIZE, REDIS_EXPIRY

logger = logging.getLogger(__name__)

class MemoryService:
    def __init__(self) -> None:
        # MongoDB Setup
        self.mongo_uri = os.getenv("MONGODB_URI")
        if not self.mongo_uri:
            logger.error("MONGODB_URI not found in .env")
            raise ValueError("MONGODB_URI not found")
        
        try:
            self.mongo_client = AsyncIOMotorClient(self.mongo_uri)
            self.db = self.mongo_client.discord_bot
            self.conversations = self.db.conversations
            logger.info("Connected to MongoDB")
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise

        # Redis Setup
        # Use RedisManager for singleton connection
        from src.services.redis_manager import RedisManager
        self.redis = RedisManager.get_client()


    async def add_message(self, user_id: int, role: str, content: str) -> None:
        """Adds a message to both Redis (short-term) and MongoDB (long-term)."""
        message_data = {
            "role": role,
            "parts": [content], # Gemini format
            "timestamp": time.time()
        }
        
        # 1. Store in Redis (Short-term cache) - Use pipeline for atomic operations
        redis_key = f"chat:{user_id}"
        
        # Create pipeline for atomic execution
        pipe = self.redis.pipeline()
        pipe.rpush(redis_key, json.dumps(message_data))
        # Trim to last N messages (Short-term memory window)
        pipe.ltrim(redis_key, -MEMORY_WINDOW_SIZE, -1)
        # Set expiry
        pipe.expire(redis_key, REDIS_EXPIRY)
        await pipe.execute()

        # 2. Store in MongoDB (Long-term archive)
        await self.conversations.insert_one({
            "user_id": user_id,
            **message_data
        })

    async def get_recent_history(self, user_id: int, limit: int = MEMORY_WINDOW_SIZE) -> List[Dict[str, Any]]:
        """Retrieves recent conversation history from Redis, falling back to MongoDB."""
        redis_key = f"chat:{user_id}"
        
        # 1. Try Redis first
        raw_messages = await self.redis.lrange(redis_key, 0, -1)
        history = []
        
        if raw_messages:
            for raw_msg in raw_messages:
                try:
                    msg = json.loads(raw_msg)
                    # Handle different message formats (legacy vs new)
                    parts = msg.get("parts", [])
                    if not parts and "content" in msg:
                        parts = [msg["content"]]
                    
                    if parts:
                        history.append({
                            "role": msg.get("role", "user"),
                            "parts": parts
                        })
                except (json.JSONDecodeError, KeyError) as e:
                    logger.warning(f"Skipping malformed message in Redis: {e}")
                    continue
        
        # 2. If Redis is empty or has few messages, fetch from MongoDB
        if len(history) < limit:
            remaining = limit - len(history)
            # Fetch most recent messages from MongoDB, sorted by timestamp descending
            cursor = self.conversations.find(
                {"user_id": user_id}
            ).sort("timestamp", -1).limit(remaining)
            
            mongo_history = []
            async for doc in cursor:
                # Handle different message formats (legacy vs new)
                parts = doc.get("parts", [])
                if not parts and "content" in doc:
                    parts = [doc["content"]]
                
                if parts:
                    mongo_history.append({
                        "role": doc.get("role", "user"),
                        "parts": parts
                    })
            
            # MongoDB returns newest first, so reverse to get chronological order
            mongo_history.reverse()
            
            # Combine: Oldest (Mongo) -> Newest (Redis)
            # Note: If Redis has data, it might overlap with Mongo if not careful.
            # But since we only fetch if Redis is empty/low, and Mongo is source of truth...
            # A simple strategy: If Redis is empty, load from Mongo and populate Redis.
            
            if not history and mongo_history:
                history = mongo_history
                # Repopulate Redis for next time (optional but good for performance)
                # We won't do it here to avoid complexity, just return the data.
            elif history and mongo_history:
                 # If we have partial data in Redis, it's tricky to merge without duplicates.
                 # For now, just return what we have in Redis if it's not empty, 
                 # OR if Redis is very low (e.g. < 2 msgs), maybe just use Mongo?
                 # Let's stick to: If Redis has data, use it. If Redis is EMPTY, use Mongo.
                 # This handles the "restart" case where Redis is wiped/expired but Mongo has data.
                 pass
        
        # If history is still empty after checking Redis, try Mongo exclusively for the restart case
        if not history:
             cursor = self.conversations.find(
                {"user_id": user_id}
            ).sort("timestamp", -1).limit(limit)
             
             mongo_history = []
             async for doc in cursor:
                mongo_history.append({
                    "role": doc["role"],
                    "parts": doc["parts"]
                })
             mongo_history.reverse()
             history = mongo_history

        return history

    async def clear_history(self, user_id: int) -> None:
        """Clears short-term history from Redis."""
        redis_key = f"chat:{user_id}"
        await self.redis.delete(redis_key)

    # ===== Multi-User Conversation Memory Methods =====

    async def add_channel_message(
        self, 
        channel_id: int, 
        user_id: int, 
        username: str, 
        content: str, 
        mentions: Optional[List[int]] = None
    ) -> None:
        """Adds a message to channel-level conversation tracking."""
        # Input validation
        if channel_id <= 0 or user_id <= 0:
            raise ValueError("Invalid channel_id or user_id")
        if not content or len(content) > 2000:
            raise ValueError("Invalid content length")
        if not username or len(username) > 100:
            raise ValueError("Invalid username")
        
        if mentions is None:
            mentions = []
        
        message_data = {
            "channel_id": channel_id,
            "user_id": user_id,
            "username": username,
            "content": content,
            "mentions": mentions,
            "timestamp": time.time(),
            "role": "user"
        }
        
        # 1. Store in Redis (Short-term channel cache)
        redis_key = f"channel:{channel_id}"
        
        pipe = self.redis.pipeline()
        pipe.rpush(redis_key, json.dumps(message_data))
        # Trim to last N messages
        pipe.ltrim(redis_key, -MEMORY_WINDOW_SIZE, -1)
        # Set expiry
        pipe.expire(redis_key, REDIS_EXPIRY)
        await pipe.execute()
        
        # 2. Store in MongoDB (Long-term archive)
        await self.conversations.insert_one(message_data)
        
        # 3. Update user relationship scores if there are mentions
        if mentions:
            for mentioned_user_id in mentions:
                await self._update_relationship_score(user_id, mentioned_user_id)

    async def get_channel_context(
        self, 
        channel_id: int, 
        lookback: int = 20
    ) -> List[Dict[str, Any]]:
        """Retrieves recent channel conversation history."""
        redis_key = f"channel:{channel_id}"
        raw_messages = await self.redis.lrange(redis_key, -lookback, -1)
        
        context = []
        for raw_msg in raw_messages:
            msg = json.loads(raw_msg)
            context.append({
                "username": msg["username"],
                "user_id": msg["user_id"],
                "content": msg["content"],
                "mentions": msg.get("mentions", []),
                "timestamp": msg["timestamp"]
            })
        
        return context

    async def get_user_relationships(self, user_id: int) -> Dict[int, float]:
        """Gets user relationship scores (who they interact with most)."""
        redis_key = f"relationships:{user_id}"
        raw_data = await self.redis.hgetall(redis_key)
        
        # Convert string keys back to ints and string scores to floats
        relationships = {
            int(uid): float(score) 
            for uid, score in raw_data.items()
        }
        
        # Sort by score descending
        return dict(sorted(relationships.items(), key=lambda x: x[1], reverse=True))

    async def get_conversation_participants(
        self, 
        channel_id: int, 
        time_window: int = 3600
    ) -> List[Dict[str, Any]]:
        """Gets active participants in a channel within a time window (seconds)."""
        current_time = time.time()
        cutoff_time = current_time - time_window
        
        # Query MongoDB for recent participants
        pipeline = [
            {
                "$match": {
                    "channel_id": channel_id,
                    "timestamp": {"$gte": cutoff_time}
                }
            },
            {
                "$group": {
                    "_id": "$user_id",
                    "username": {"$first": "$username"},
                    "message_count": {"$sum": 1},
                    "last_active": {"$max": "$timestamp"}
                }
            },
            {
                "$sort": {"message_count": -1}
            }
        ]
        
        participants = []
        async for doc in self.conversations.aggregate(pipeline):
            participants.append({
                "user_id": doc["_id"],
                "username": doc["username"],
                "message_count": doc["message_count"],
                "last_active": doc["last_active"]
            })
        
        return participants

    async def _update_relationship_score(
        self, 
        user_id: int, 
        mentioned_user_id: int
    ) -> None:
        """Updates relationship score between two users (private method)."""
        if user_id <= 0 or mentioned_user_id <= 0:
            logger.warning(f"Invalid user IDs: {user_id}, {mentioned_user_id}")
            return
        
        redis_key = f"relationships:{user_id}"
        
        # Increment score for this relationship
        await self.redis.hincrby(redis_key, str(mentioned_user_id), 1)
        
        # Set expiry to prevent stale data (30 days)
        await self.redis.expire(redis_key, 30 * 24 * 3600)
