import disnake
from disnake.ext import commands
import logging
from typing import Optional
from src.services.analytics import AnalyticsService
from src.config import ANALYTICS_CACHE_TTL, ANALYTICS_DEFAULT_DAYS
import io

logger = logging.getLogger(__name__)

class AnalyticsCommands(commands.Cog):
    """Commands for server analytics and insights."""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        try:
            self.analytics = AnalyticsService()
            logger.info("Analytics Service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Analytics Service: {e}")
            self.analytics = None
        
        # Simple cache for expensive operations
        self.cache = {}
        self.cache_times = {}
    
    def _is_cached(self, key: str) -> bool:
        """Check if result is cached and still valid."""
        import time
        if key in self.cache and key in self.cache_times:
            if time.time() - self.cache_times[key] < ANALYTICS_CACHE_TTL:
                return True
        return False
    
    def _set_cache(self, key: str, value: any):
        """Cache a result."""
        import time
        self.cache[key] = value
        self.cache_times[key] = time.time()
    
    @commands.command(name="server_stats")
    async def server_stats(self, ctx: commands.Context, days: Optional[int] = None):
        """
        Get server activity statistics.
        
        Usage: !server_stats [days]
        Example: !server_stats 7
        """
        if not self.analytics:
            await ctx.send("❌ Analytics service not available")
            return
        
        if days is None:
            days = ANALYTICS_DEFAULT_DAYS
        
        try:
            await ctx.send(f"📊 Analyzing last {days} days...")
            
            # Check cache
            cache_key = f"stats_{days}"
            if self._is_cached(cache_key):
                stats = self.cache[cache_key]
            else:
                stats = await self.analytics.get_server_stats(days)
                self._set_cache(cache_key, stats)
            
            if not stats:
                await ctx.send("❌ No data available")
                return
            
            # Create embed
            embed = disnake.Embed(
                title=f"📈 Server Statistics - Last {days} Days",
                color=disnake.Color.blue()
            )
            
            embed.add_field(
                name="💬 Total Messages",
                value=f"{stats.get('total_messages', 0):,}",
                inline=True
            )
            embed.add_field(
                name="👥 Active Users",
                value=stats.get('unique_users', 0),
                inline=True
            )
            embed.add_field(
                name="📊 Avg/Day",
                value=f"{stats.get('avg_messages_per_day', 0):.1f}",
                inline=True
            )
            
            if stats.get('most_active_user'):
                embed.add_field(
                    name="🏆 Most Active",
                    value=f"{stats['most_active_user']} ({stats['most_active_count']} msgs)",
                    inline=False
                )
            
            embed.set_footer(text="Updated every 15 minutes")
            
            await ctx.send(embed=embed)
            logger.info(f"Sent server stats for {days} days")
            
        except Exception as e:
            logger.error(f"Failed to get server stats: {e}")
            await ctx.send(f"❌ Failed: {e}")
    
    @commands.command(name="top_topics")
    async def top_topics(self, ctx: commands.Context, count: Optional[int] = 5):
        """
        Get trending topics/keywords.
        
        Usage: !top_topics [count]
        Example: !top_topics 10
        """
        if not self.analytics:
            await ctx.send("❌ Analytics service not available")
            return
        
        try:
            await ctx.send(f"🔍 Finding top {count} topics...")
            
            topics = await self.analytics.get_topic_trends(days=7, limit=count)
            
            if not topics:
                await ctx.send("🤷 No topics found")
                return
            
            # Create embed
            embed = disnake.Embed(
                title=f"🔥 Top {count} Topics (Last 7 Days)",
                color=disnake.Color.orange()
            )
            
            description = "\n".join([
                f"{i+1}. **{topic}** - {freq} mentions"
                for i, (topic, freq) in enumerate(topics)
            ])
            
            embed.description = description
            embed.set_footer(text="Based on keyword frequency analysis")
            
            await ctx.send(embed=embed)
            logger.info(f"Sent top {count} topics")
            
        except Exception as e:
            logger.error(f"Failed to get top topics: {e}")
            await ctx.send(f"❌ Failed: {e}")
    
    @commands.command(name="activity_graph")
    async def activity_graph(self, ctx: commands.Context, days: Optional[int] = 7):
        """
        Generate activity graph visualization.
        
        Usage: !activity_graph [days]
        Example: !activity_graph 14
        """
        if not self.analytics:
            await ctx.send("❌ Analytics service not available")
            return
        
        try:
            await ctx.send(f"📊 Generating activity graph for last {days} days...")
            
            # Generate graph
            image_bytes = await self.analytics.generate_activity_graph(days)
            
            if not image_bytes:
                await ctx.send("❌ Failed to generate graph")
                return
            
            # Send as file
            file = disnake.File(io.BytesIO(image_bytes), filename="activity_graph.png")
            embed = disnake.Embed(
                title=f"📈 Server Activity - Last {days} Days",
                color=disnake.Color.green()
            )
            embed.set_image(url="attachment://activity_graph.png")
            
            await ctx.send(file=file, embed=embed)
            logger.info(f"Sent activity graph for {days} days")
            
        except Exception as e:
            logger.error(f"Failed to generate activity graph: {e}")
            await ctx.send(f"❌ Failed: {e}")

def setup(bot: commands.Bot):
    bot.add_cog(AnalyticsCommands(bot))
