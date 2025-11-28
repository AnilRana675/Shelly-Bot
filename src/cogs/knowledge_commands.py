import disnake
from disnake.ext import commands
import logging
from typing import Optional
from src.services.rag import RAGService
import google.generativeai as genai
import os

logger = logging.getLogger(__name__)

class KnowledgeCommands(commands.Cog):
    """Commands for managing Shelly's knowledge base."""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.rag: Optional[RAGService] = None
        
        # Gemini for quiz generation
        self.api_key = os.getenv("GOOGLE_API_KEY")
        if self.api_key:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(model_name="gemini-2.5-flash")
    
    async def cog_load(self):
        """Initialize RAG service when cog loads."""
        # Get RAG from Chat cog if available
        chat_cog = self.bot.get_cog("Chat")
        if chat_cog and hasattr(chat_cog, 'llm') and chat_cog.llm:
            self.rag = chat_cog.llm.rag
            logger.info("Knowledge Commands using RAG from Chat cog")
        else:
            logger.warning("RAG service not available yet")
    
    @commands.command(name="teach")
    async def teach(self, ctx: commands.Context, topic: str, *, content: str):
        """
        Teach Shelly new knowledge.
        
        Usage: !teach <topic> <content>
        Example: !teach anime Naruto is about ninjas and friendship
        """
        if not self.rag:
            await ctx.send("❌ Knowledge base not available")
            return
        
        try:
            await ctx.send(f"📚 Learning about **{topic}**...")
            
            # Add to knowledge base
            source = f"user_{ctx.author.name}"
            await self.rag.ingest_with_topic(
                text=content,
                source=source,
                topic=topic,
                added_by=ctx.author.name
            )
            
            await ctx.send(f"✅ Got it! I've learned about **{topic}**!")
            logger.info(f"User {ctx.author.name} taught topic '{topic}'")
            
        except Exception as e:
            logger.error(f"Failed to teach: {e}")
            await ctx.send(f"❌ Failed to learn: {e}")
    
    @commands.command(name="ask")
    async def ask(self, ctx: commands.Context, *, question: str):
        """
        Ask Shelly a question using her knowledge base.
        
        Usage: !ask <question>
        Example: !ask what do you know about Naruto?
        """
        if not self.rag:
            await ctx.send("❌ Knowledge base not available")
            return
        
        try:
            await ctx.send("🔍 Searching my knowledge...")
            
            # Retrieve relevant knowledge
            context = await self.rag.retrieve(question, k=5)
            
            if not context:
                await ctx.send("🤷 I don't have any knowledge about that yet. Use `!teach` to teach me!")
                return
            
            # Generate answer using LLM
            context_text = "\n".join(context)
            prompt = f"""Based on the following knowledge from my database, answer the user's question.

Knowledge:
{context_text}

Question: {question}

Provide a helpful answer based on the knowledge above. If the knowledge doesn't fully answer the question, say so."""
            
            response = await self.model.generate_content_async(prompt)
            answer = response.text.strip()
            
            # Send answer in embed
            embed = disnake.Embed(
                title="📖 From My Knowledge Base",
                description=answer,
                color=disnake.Color.blue()
            )
            embed.set_footer(text=f"Based on {len(context)} knowledge entries")
            
            await ctx.send(embed=embed)
            logger.info(f"Answered question: {question[:50]}...")
            
        except Exception as e:
            logger.error(f"Failed to answer question: {e}")
            await ctx.send(f"❌ Failed to answer: {e}")
    
    @commands.command(name="knowledge")
    async def knowledge(self, ctx: commands.Context, topic: Optional[str] = None):
        """
        List what Shelly knows.
        
        Usage: !knowledge [topic]
        Example: !knowledge anime
        """
        if not self.rag:
            await ctx.send("❌ Knowledge base not available")
            return
        
        try:
            if topic:
                # List knowledge for specific topic
                items = await self.rag.list_knowledge_by_topic(topic)
                
                if not items:
                    await ctx.send(f"🤷 I don't know anything about **{topic}** yet.")
                    return
                
                embed = disnake.Embed(
                    title=f"📚 Knowledge about: {topic}",
                    color=disnake.Color.green()
                )
                
                # Show up to 5 items
                for i, item in enumerate(items[:5]):
                    content_preview = item['content'][:100] + "..." if len(item['content']) > 100 else item['content']
                    embed.add_field(
                        name=f"Entry {i+1} (by {item['added_by']})",
                        value=content_preview,
                        inline=False
                    )
                
                if len(items) > 5:
                    embed.set_footer(text=f"Showing 5 of {len(items)} entries")
                
                await ctx.send(embed=embed)
                
            else:
                # List all topics
                topics = await self.rag.list_topics()
                
                if not topics:
                    await ctx.send("🤷 I don't have any knowledge yet. Teach me with `!teach`!")
                    return
                
                embed = disnake.Embed(
                    title="📚 My Knowledge Topics",
                    description="\n".join([f"• **{topic}**" for topic in topics]),
                    color=disnake.Color.green()
                )
                embed.set_footer(text=f"{len(topics)} topics total | Use !knowledge <topic> to see details")
                
                await ctx.send(embed=embed)
                
        except Exception as e:
            logger.error(f"Failed to list knowledge: {e}")
            await ctx.send(f"❌ Failed: {e}")
    
    @commands.command(name="forget")
    async def forget(self, ctx: commands.Context, topic: str):
        """
        Make Shelly forget a topic.
        
        Usage: !forget <topic>
        Example: !forget anime
        """
        if not self.rag:
            await ctx.send("❌ Knowledge base not available")
            return
        
        try:
            await ctx.send(f"🗑️ Forgetting about **{topic}**...")
            
            deleted_count = await self.rag.delete_by_topic(topic)
            
            if deleted_count > 0:
                await ctx.send(f"✅ Forgot {deleted_count} entries about **{topic}**")
                logger.info(f"User {ctx.author.name} deleted topic '{topic}' ({deleted_count} items)")
            else:
                await ctx.send(f"🤷 I didn't know anything about **{topic}**")
                
        except Exception as e:
            logger.error(f"Failed to forget: {e}")
            await ctx.send(f"❌ Failed: {e}")
    
    @commands.command(name="quiz")
    async def quiz(self, ctx: commands.Context, topic: Optional[str] = None):
        """
        Get a quiz question from Shelly's knowledge.
        
        Usage: !quiz [topic]
        Example: !quiz anime
        """
        if not self.rag:
            await ctx.send("❌ Knowledge base not available")
            return
        
        try:
            # Get knowledge for topic or random topic
            if topic:
                knowledge_items = await self.rag.list_knowledge_by_topic(topic)
            else:
                # Get random topic
                topics = await self.rag.list_topics()
                if not topics:
                    await ctx.send("🤷 I don't have any knowledge to quiz you on yet!")
                    return
                import random
                topic = random.choice(topics)
                knowledge_items = await self.rag.list_knowledge_by_topic(topic)
           
            if not knowledge_items:
                await ctx.send(f"🤷 I don't have enough knowledge about **{topic}** to create a quiz")
                return
            
            await ctx.send(f"📝 Creating quiz about **{topic}**...")
            
            # Combine knowledge
            knowledge_text = "\n".join([item['content'] for item in knowledge_items[:5]])
            
            # Generate quiz using LLM
            prompt = f"""Based on the following knowledge, create ONE multiple choice quiz question.

Knowledge:
{knowledge_text}

Format your response EXACTLY like this:
Question: [Your question here]
A) [Option A]
B) [Option B]
C) [Option C]
D) [Option D]
Correct Answer: [A, B, C, or D]

Make it interesting and test real understanding!"""
            
            response = await self.model.generate_content_async(prompt)
            quiz_text = response.text.strip()
            
            # Send quiz
            embed = disnake.Embed(
                title=f"🎯 Quiz: {topic}",
                description=quiz_text,
                color=disnake.Color.purple()
            )
            embed.set_footer(text="React with 🅰️ 🅱️ ️©️ 🇩 to answer!")
            
            await ctx.send(embed=embed)
            logger.info(f"Generated quiz for topic '{topic}'")
            
        except Exception as e:
            logger.error(f"Failed to create quiz: {e}")
            await ctx.send(f"❌ Failed: {e}")

def setup(bot: commands.Bot):
    bot.add_cog(KnowledgeCommands(bot))
