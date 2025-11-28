import os
import logging
import time
from typing import Dict, List, Tuple, Any
from collections import Counter
import re
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
from io import BytesIO

logger = logging.getLogger(__name__)

class AnalyticsService:
    """Service for server analytics and insights."""
    
    def __init__(self):
        """Initialize analytics service with MongoDB connection."""
        self.mongo_uri = os.getenv("MONGODB_URI")
        if not self.mongo_uri:
            logger.error("MONGODB_URI not found")
            raise ValueError("MONGODB_URI not found")
        
        try:
            self.mongo_client = AsyncIOMotorClient(self.mongo_uri)
            self.db = self.mongo_client.discord_bot
            self.conversations = self.db.conversations
            logger.info("Analytics Service connected to MongoDB")
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
    
    async def get_server_stats(self, days: int = 7) -> Dict[str, Any]:
        """
        Get server activity statistics.
        
        Args:
            days: Number of days to analyze
        
        Returns:
            Dict with stats: message_count, active_users, avg_sentiment, etc.
        """
        cutoff_time = time.time() - (days * 24 * 3600)
        
        try:
            # Count total messages
            total_messages = await self.conversations.count_documents({
                "timestamp": {"$gte": cutoff_time},
                "role": "user"
            })
            
            # Count unique users
            pipeline_users = [
                {"$match": {"timestamp": {"$gte": cutoff_time}, "role": "user"}},
                {"$group": {"_id": "$user_id"}},
                {"$count": "unique_users"}
            ]
            users_result = await self.conversations.aggregate(pipeline_users).to_list(1)
            unique_users = users_result[0]["unique_users"] if users_result else 0
            
            # Get most active user
            pipeline_active = [
                {"$match": {"timestamp": {"$gte": cutoff_time}, "role": "user"}},
                {"$group": {
                    "_id": "$username",
                    "message_count": {"$sum": 1}
                }},
                {"$sort": {"message_count": -1}},
                {"$limit": 1}
            ]
            active_result = await self.conversations.aggregate(pipeline_active).to_list(1)
            most_active = active_result[0] if active_result else None
            
            stats = {
                "days": days,
                "total_messages": total_messages,
                "unique_users": unique_users,
                "avg_messages_per_day": round(total_messages / days, 1) if days > 0 else 0,
                "most_active_user": most_active["_id"] if most_active else "N/A",
                "most_active_count": most_active["message_count"] if most_active else 0
            }
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get server stats: {e}")
            return {}
    
    async def get_topic_trends(self, days: int = 7, limit: int = 10) -> List[Tuple[str, int]]:
        """
        Get trending topics/keywords from conversations.
        
        Args:
            days: Number of days to analyze
            limit: Number of top topics to return
        
        Returns:
            List of (keyword, frequency) tuples
        """
        cutoff_time = time.time() - (days * 24 * 3600)
        
        try:
            # Get all messages
            cursor = self.conversations.find({
                "timestamp": {"$gte": cutoff_time},
                "role": "user",
                "content": {"$exists": True}
            })
            
            # Extract keywords
            word_counter = Counter()
            async for msg in cursor:
                content = msg.get("content", "")
                # Simple keyword extraction (words > 4 chars)
                words = re.findall(r'\b[a-zA-Z]{5,}\b', content.lower())
                # Filter out common words
                stopwords = {'about', 'would', 'could', 'should', 'think', 'please', 'thanks', 'hello'}
                keywords = [w for w in words if w not in stopwords]
                word_counter.update(keywords)
            
            # Return top keywords
            return word_counter.most_common(limit)
            
        except Exception as e:
            logger.error(f"Failed to get topic trends: {e}")
            return []
    
    async def get_sentiment_timeline(self, days: int = 7) -> List[Dict[str, Any]]:
        """
        Get sentiment over time (daily averages).
        
        Note: This is a simplified version. For production, you'd want
        actual sentiment scores stored in the database.
        
        Returns:
            List of{"date": timestamp, "sentiment": score, "message_count": count}
        """
        cutoff_time = time.time() - (days * 24 * 3600)
        
        try:
            # Group by day
            pipeline = [
                {"$match": {
                    "timestamp": {"$gte": cutoff_time},
                    "role": "user"
                }},
                {"$group": {
                    "_id": {
                        "$subtract": [
                            {"$toLong": "$timestamp"},
                            {"$mod": [{"$toLong": "$timestamp"}, 86400]}
                        ]
                    },
                    "count": {"$sum": 1}
                }},
                {"$sort": {"_id": 1}}
            ]
            
            results = await self.conversations.aggregate(pipeline).to_list(None)
            
            # Convert to timeline format
            timeline = []
            for result in results:
                timeline.append({
                    "date": result["_id"],
                    "message_count": result["count"],
                    "sentiment": 0.5  # Placeholder - would calculate actual sentiment
                })
            
            return timeline
            
        except Exception as e:
            logger.error(f"Failed to get sentiment timeline: {e}")
            return []
    
    def _generate_plot_sync(self, timeline: List[Dict[str, Any]], days: int) -> bytes:
        """Synchronous matplotlib plot generation (to be wrapped in thread)."""
        if not timeline:
            return None
        
        # Extract data
        dates = [t["date"] for t in timeline]
        counts = [t["message_count"] for t in timeline]
        
        # Create plot
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.plot(range(len(dates)), counts, marker='o', linewidth=2, color='#5865F2')
        ax.fill_between(range(len(dates)), counts, alpha=0.3, color='#5865F2')
        
        ax.set_xlabel('Days Ago', fontsize=12)
        ax.set_ylabel('Message Count', fontsize=12)
        ax.set_title(f'Server Activity - Last {days} Days', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3)
        
        # Reverse x-axis so most recent is on right
        ax.set_xlim(len(dates)-1, 0)
        
        # Save to bytes
        buf = BytesIO()
        plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        buf.seek(0)
        plt.close()
        
        return buf.read()
    
    async def generate_activity_graph(self, days: int = 7) -> bytes:
        """
        Generate activity graph as PNG image (non-blocking).
        
        Returns:
            PNG image bytes
        """
        try:
            # Get timeline data
            timeline = await self.get_sentiment_timeline(days)
            
            if not timeline:
                return None
            
            # Run matplotlib in separate thread to avoid blocking
            return await asyncio.to_thread(self._generate_plot_sync, timeline, days)
            
        except Exception as e:
            logger.error(f"Failed to generate activity graph: {e}")
            return None
    
    async def generate_sentiment_graph(self, days: int = 7) -> bytes:
        """
        Generate sentiment timeline graph.
        
        Returns:
            PNG image bytes
        """
        # Similar to activity graph but for sentiment
        # Placeholder for now
        return await self.generate_activity_graph(days)
    
    async def cleanup(self) -> None:
        """Cleanup resources on shutdown."""
        try:
            if hasattr(self, 'mongo_client'):
                self.mongo_client.close()
                logger.info("Analytics Service MongoDB connection closed")
        except Exception as e:
            logger.error(f"Error during analytics service cleanup: {e}")
