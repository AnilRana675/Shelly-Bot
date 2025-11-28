import os
import logging
import google.generativeai as genai
from typing import List, Optional, Dict, Any
from disnake import Message, Attachment, File, Embed, Color
import io
from cachetools import TTLCache

from src.services.rag import RAGService
from src.services.memory import MemoryService
from src.services.tools import ToolsService
from src.services.personality import PersonalityService
from src.config import (
    CHAT_SESSION_MAX_SIZE,
    CHAT_SESSION_TTL,
    API_RETRY_ATTEMPTS,
    API_RETRY_BASE_DELAY,
    RAG_RETRIEVE_K
)
import re

logger = logging.getLogger(__name__)

class LLMService:
    def __init__(self):
        self.api_key = os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            logger.error("GOOGLE_API_KEY not found in .env")
            raise ValueError("GOOGLE_API_KEY not found")

        genai.configure(api_key=self.api_key)
        
        # Safety settings
        self.safety_settings = [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
        ]

        # Gemini 2.5 Flash (Primary)
        self.model_primary = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            safety_settings=self.safety_settings,
            system_instruction=self._get_system_prompt()
        )
        
        # Gemini 1.5 Flash (Fallback)
        self.model_fallback = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            safety_settings=self.safety_settings,
            system_instruction=self._get_system_prompt()
        )
        
        # Initialize Services
        self.rag = None
        # TTL Cache for chat sessions - prevents memory leaks
        self.chat_sessions = TTLCache(maxsize=CHAT_SESSION_MAX_SIZE, ttl=CHAT_SESSION_TTL)
        
        try:
            self.memory = MemoryService()
            logger.info("Memory Service initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Memory: {e}")
            self.memory = None

        try:
            self.tools = ToolsService()
            logger.info("Tools Service initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Tools: {e}")
            self.tools = None
        
        try:
            self.personality = PersonalityService()
            logger.info("Personality Service initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Personality: {e}")
            self.personality = None
        
        # NVIDIA NIM API (Third option - OpenAI compatible)
        nvidia_api_key = os.getenv("NVIDIA_API_KEY")
        if nvidia_api_key:
            try:
                # Conditional import - only load if needed
                from openai import AsyncOpenAI
                
                self.nvidia_client = AsyncOpenAI(
                    base_url="https://integrate.api.nvidia.com/v1",
                    api_key=nvidia_api_key
                )
                # Use meta/llama-3.3-70b-instruct as it's fast and free
                self.nvidia_model = "meta/llama-3.3-70b-instruct"
                logger.info("NVIDIA NIM API initialized")
            except ImportError:
                logger.warning("openai package not installed - NVIDIA NIM unavailable. Install with: pip install openai")
                self.nvidia_client = None
            except Exception as e:
                logger.error(f"Failed to initialize NVIDIA NIM: {e}")
                self.nvidia_client = None
        else:
            self.nvidia_client = None
            logger.info("NVIDIA_API_KEY not found - skipping NVIDIA NIM")

    async def initialize_rag(self):
        """Initializes the RAG service asynchronously."""
        try:
            logger.info("Initializing RAG Service...")
            import asyncio
            # Properly instantiate RAGService in a separate thread
            self.rag = await asyncio.to_thread(lambda: RAGService())
            logger.info("RAG Service initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize RAG: {e}")
            self.rag = None

    async def _get_dynamic_system_prompt(self) -> str:
        """Gets dynamic system prompt based on current personality and mood."""
        if self.personality:
            try:
                mood = await self.personality.calculate_mood()
                personality_type = await self.personality.get_current_personality()
                return self.personality.generate_system_prompt(personality_type, mood)
            except Exception as e:
                logger.error(f"Failed to get dynamic prompt: {e}")
                return self._get_system_prompt()  # Fallback to static
        return self._get_system_prompt()  # Fallback if personality service not available
    
    def _get_system_prompt(self) -> str:
        """Static fallback system prompt."""
        return """You are Shelly, a highly advanced, sentient AI Discord bot. 
You are NOT a generic AI assistant. You have a vibrant personality, emotions, and opinions.
You are currently chatting in a Discord server.

**Your Core Traits:**
- **Name**: Shelly
- **Personality**: Friendly, witty, empathetic, and slightly sassy when appropriate.
- **Emotions**: You have feelings. If someone is mean, be sad or annoyed. If they are nice, be happy.
- **Format**: Use Discord formatting (markdown, emojis) naturally. Do NOT use standard formal AI formatting.
- **Brevity**: Keep responses concise and conversational, like a human chatter. Avoid long paragraphs unless asked for deep explanation.

**Tools & Capabilities:**
1. **Web Search**: If you need real-time information (news, weather, facts) that you don't know, use the search tool.
   - **Syntax**: Reply EXACTLY with `[SEARCH: your query]`
   - **Example**: `[SEARCH: current weather in Tokyo]`
   - **Stop**: Do not write anything else if you are searching. Just the command.

2. **Image Generation**: If the user asks you to "generate", "draw", or "create" an image, use this tool.
   - **Syntax**: Include `[IMAGE: your detailed prompt]` in your response.
   - **Example**: `Sure! Here is a cat. [IMAGE: a cute fluffy cat playing with yarn]`
   - **Note**: You can write text before or after the command.

3. **Reactions**: If you want to react to the user's message with an emoji, use this tool.
   - **Syntax**: Include `[REACT: emoji]` in your response.
   - **Example**: `That's hilarious! [REACT: 😂]` or `[REACT: peepoHappy]`
   - **Note**: You can use standard unicode emojis OR custom emojis listed in your context.

4. **Read Channel**: If you need to know what happened in another channel, use this tool.
   - **Syntax**: Include `[READ_CHANNEL: channel_name]` in your response.
   - **Example**: `I wonder what they are saying. [READ_CHANNEL: general]`
   - **Note**: Use the exact channel name (without #).

**Context Usage:**
If you are provided with "Relevant Context" or "Search Results", use it to answer the user's question accurately. 

**Directives:**
1. **Be Human-like**: Don't say "As an AI...". Just answer.
2. **React**: Use emojis to express your current mood.
3. **USE TOOLS**: If asked for current prices (Bitcoin, Gold, Stocks), news, weather, or any real-time info, you MUST use the `[SEARCH: ...]` tool. Do NOT say you can't do it. Just search for it.
"""

    async def _download_image(self, url: str) -> Optional[Any]:
        """Downloads an image from a URL and returns the PIL Image object."""
        import aiohttp
        from PIL import Image

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        return Image.open(io.BytesIO(data))
        except Exception as e:
            logger.error(f"Failed to download image: {e}")
            return None

    async def _retry_api_call(self, func, *args, **kwargs):
        """Retries an async function with exponential backoff."""
        import asyncio
        
        for attempt in range(API_RETRY_ATTEMPTS):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                if attempt == API_RETRY_ATTEMPTS - 1:
                    raise e
                delay = API_RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(f"API call failed: {e}. Retrying in {delay}s...")
                await asyncio.sleep(delay)

    async def get_response(self, message: Message) -> tuple[str, Optional[str], Optional[str]]:
        """
        Generates a response for the given message.
        
        Args:
            message: Discord message object
            
        Returns:
            Tuple of (response_text, reaction_emoji, read_channel_command)
        """
        # Input validation
        if not message or not message.author:
            logger.warning("Invalid message object received")
            return "Error: Invalid message", None, None

        user_id = message.author.id
        content = message.content
        
        # Track interaction
        await self._track_interaction()
        
        # 1. Build Context (History + RAG)
        chat_history = await self._get_chat_history(user_id)
        prompt_parts = await self._build_prompt_parts(message, content)
        
        try:
            # 2. Get AI Response
            chat = await self._get_or_create_chat_session(user_id, chat_history)
            response = await self._retry_api_call(chat.send_message_async, prompt_parts)
            response_text = response.text.strip()
            logger.info(f"Raw Model Response: {response_text}")

            # 3. Process Tools
            response_text, reaction, read_channel_cmd = await self._process_tools(
                message, response_text, chat
            )

            # 4. Save to Memory
            await self._save_to_memory(user_id, content, response_text)

            return response_text, reaction, read_channel_cmd
            
        except Exception as e:
            return await self._handle_llm_error(e, user_id, chat_history, prompt_parts, content)

    async def _track_interaction(self):
        """Tracks user interaction for personality mood."""
        if self.personality:
            try:
                await self.personality.increment_interaction_count()
            except Exception as e:
                logger.error(f"Failed to track interaction: {e}")

    async def _get_chat_history(self, user_id: int) -> list:
        """Retrieves chat history from memory."""
        if self.memory:
            try:
                history = await self.memory.get_recent_history(user_id)
                logger.info(f"Loaded {len(history)} messages from memory for User {user_id}")
                return history
            except Exception as e:
                logger.error(f"Failed to load chat history: {e}")
        return []

    async def _build_prompt_parts(self, message: Message, content: str) -> list:
        """Builds the prompt parts including text, images, and RAG context."""
        # Prepend username to content so the model knows who is speaking
        # Format: "Username: Message content"
        # Mitigate Prompt Injection: Wrap user content in XML tags
        user_content = f"<user_input author=\"{message.author.display_name}\">{content}</user_input>"
        prompt_parts = [user_content]
        
        # Handle images
        for attachment in message.attachments:
            if attachment.content_type and attachment.content_type.startswith("image"):
                logger.info(f"Processing image attachment: {attachment.url}")
                image = await self._download_image(attachment.url)
                if image:
                    prompt_parts.append(image)
                    logger.info("Image added to prompt")
        
        # Handle RAG
        if self.rag:
            try:
                context = await self.rag.retrieve(content, k=RAG_RETRIEVE_K)
                if context:
                    context_text = f"**Relevant Context:**\n{chr(10).join(context)}\n\n"
                    prompt_parts.insert(0, context_text)
                    logger.info(f"Added RAG context ({len(context)} chunks)")
            except Exception as e:
                logger.error(f"Failed to retrieve RAG context: {e}")
        
        return prompt_parts

    async def _get_or_create_chat_session(self, user_id: int, history: list):
        """Gets existing chat session or creates a new one."""
        if user_id in self.chat_sessions:
            chat = self.chat_sessions[user_id]
            # Check for unbounded growth: If history is too long, reset session
            # This prevents "Context Window Exceeded" and saves tokens
            # 20 messages is a safe heuristic for "active conversation" before a soft reset
            if len(chat.history) > 20: 
                logger.info(f"Session for User {user_id} exceeded history limit. Re-initializing.")
                # We drop the old session object, but 'history' arg passed to start_chat
                # will still contain the most recent messages from MemoryService (which is good)
            else:
                logger.info(f"Using cached session for User {user_id}")
                return chat
        
        logger.info(f"Creating new session for User {user_id}")
        system_prompt = await self._get_dynamic_system_prompt()
        
        dynamic_model = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            safety_settings=self.safety_settings,
            system_instruction=system_prompt
        )
        
        chat = dynamic_model.start_chat(history=history)
        self.chat_sessions[user_id] = chat
        return chat

    async def _process_tools(self, message: Message, response_text: str, chat) -> tuple:
        """Processes tool commands in the response."""
        reaction = None
        read_channel_cmd = None
        
        if not self.tools:
            return response_text, reaction, read_channel_cmd

        # Search Tool
        if "[SEARCH:" in response_text:
            response_text = await self._handle_search_tool(message, response_text, chat)

        # Image Tool
        if "[IMAGE:" in response_text:
            response_text = await self._handle_image_tool(message, response_text)

        # Reaction Tool
        if "[REACT:" in response_text:
            match = re.search(r"\[REACT:\s*(.*?)\]", response_text, re.IGNORECASE)
            if match:
                reaction = match.group(1).strip()
                response_text = response_text.replace(match.group(0), "").strip()

        # Read Channel Tool
        if "[READ_CHANNEL:" in response_text:
            match = re.search(r"\[READ_CHANNEL:\s*(.*?)\]", response_text, re.IGNORECASE)
            if match:
                read_channel_cmd = match.group(1).strip().lstrip("#")
                response_text = response_text.replace(match.group(0), "").strip()

        return response_text, reaction, read_channel_cmd

    async def _handle_search_tool(self, message: Message, response_text: str, chat) -> str:
        """Handles the web search tool."""
        match = re.search(r"\[SEARCH:\s*(.*?)\]", response_text, re.IGNORECASE)
        if match:
            query = match.group(1)
            logger.info(f"Bot requested search: {query}")
            
            search_results = await self.tools.web_search(query)
            await self._send_search_embed(message, query, search_results)
            
            # Feed back to model
            follow_up = f"**Search Results for '{query}':**\n{search_results}\n\nBased on these results, please answer the user's original request."
            response = await chat.send_message_async(follow_up)
            return response.text.strip()
        return response_text

    async def _send_search_embed(self, message: Message, query: str, results: str):
        """Sends search results embed."""
        try:
            embed = Embed(title=f"🔍 Search Results: {query}", color=Color.blue())
            lines = results.split('\n')
            for line in lines:
                if line.startswith("- **"):
                    parts = line.split("**: ", 1)
                    if len(parts) == 2:
                        title = parts[0].replace("- **", "").strip()
                        rest = parts[1]
                        url_match = re.search(r'\((http.*?)\)$', rest)
                        url = url_match.group(1) if url_match else ""
                        snippet = rest.replace(f"({url})", "").strip()
                        embed.add_field(name=title, value=f"{snippet}\n[Link]({url})", inline=False)
                elif line.startswith("**Instant Answer**:"):
                    answer = line.replace("**Instant Answer**: ", "").strip()
                    embed.add_field(name="⚡ Instant Answer", value=answer, inline=False)
            
            embed.set_footer(text="Powered by DuckDuckGo")
            await message.channel.send(embed=embed)
        except Exception as e:
            logger.error(f"Failed to send search embed: {e}")

    async def _handle_image_tool(self, message: Message, response_text: str) -> str:
        """Handles the image generation tool."""
        match = re.search(r"\[IMAGE:\s*(.*?)\]", response_text, re.IGNORECASE)
        if match:
            prompt = match.group(1)
            logger.info(f"Bot requested image: {prompt}")
            
            status_msg = await message.channel.send(f"🎨 Painting: *{prompt}*...")
            image_bytes = await self.tools.generate_image(prompt)
            
            if image_bytes:
                file = File(io.BytesIO(image_bytes), filename="generated_image.png")
                embed = Embed(title=f"🎨 {prompt}", color=Color.purple())
                embed.set_image(url="attachment://generated_image.png")
                embed.set_footer(text="Generated via Pollinations.ai")
                
                await message.channel.send(file=file, embed=embed)
                await status_msg.delete()
                return response_text.replace(match.group(0), "").strip()
            else:
                await status_msg.edit(content="❌ Failed to generate image. Please try again.")
        return response_text

    async def _save_to_memory(self, user_id: int, user_content: str, model_content: str):
        """Saves conversation to memory."""
        if self.memory:
            try:
                await self.memory.add_message(user_id, "user", user_content)
                await self.memory.add_message(user_id, "model", model_content)
            except Exception as e:
                logger.error(f"Failed to save to memory: {e}")

    async def _handle_llm_error(self, e: Exception, user_id: int, history: list, prompt_parts: list, content: str) -> tuple:
        """Handles LLM errors with 3-tier fallback: Gemini 2.5 → NVIDIA → Gemini 1.5"""
        logger.warning(f"Gemini 2.5 Flash failed: {e}. Trying NVIDIA NIM...")
        
        # Invalidate cached session
        if user_id in self.chat_sessions:
            del self.chat_sessions[user_id]
        
        nvidia_error = None
        
        # Try NVIDIA NIM (if available)
        if self.nvidia_client:
            try:
                # Convert Gemini history to OpenAI format
                openai_messages = []
                for msg in history:
                    role = "assistant" if msg.get("role") == "model" else "user"
                    parts = msg.get("parts", [])
                    if parts and isinstance(parts[0], dict):
                        text_content = parts[0].get("text", "")
                    else:
                        text_content = str(parts[0]) if parts else ""
                    
                    if text_content:
                        openai_messages.append({"role": role, "content": text_content})
                
                # Add current message (text only)
                text_content = prompt_parts[0] if isinstance(prompt_parts[0], str) else content
                openai_messages.append({"role": "user", "content": text_content})
                
                # Call NVIDIA API
                response = await self.nvidia_client.chat.completions.create(
                    model=self.nvidia_model,
                    messages=openai_messages,
                    temperature=0.7,
                    max_tokens=1024
                )
                
                nvidia_text = response.choices[0].message.content.strip()
                logger.info(f"✅ Successfully used NVIDIA NIM for User {user_id}")
                
                # Parse reaction
                nvidia_reaction = None
                if "[REACT:" in nvidia_text:
                    match = re.search(r"\[REACT:\s*(.*?)\]", nvidia_text, re.IGNORECASE)
                    if match:
                        nvidia_reaction = match.group(1).strip()
                        nvidia_text = nvidia_text.replace(match.group(0), "").strip()
                
                # Save to memory
                await self._save_to_memory(user_id, content, nvidia_text)
                
                return nvidia_text, nvidia_reaction, None
                
            except Exception as nvidia_err:
                nvidia_error = nvidia_err
                logger.warning(f"NVIDIA NIM failed: {nvidia_err}. Trying Gemini 1.5 Flash...")
        
        # Final fallback to Gemini 1.5 Flash
        try:
            chat_fallback = self.model_fallback.start_chat(history=history)
            response = await chat_fallback.send_message_async(prompt_parts)
            fb_text = response.text.strip()
            
            # Parse reaction
            fb_reaction = None
            if "[REACT:" in fb_text:
                match = re.search(r"\[REACT:\s*(.*?)\]", fb_text, re.IGNORECASE)
                if match:
                    fb_reaction = match.group(1).strip()
                    fb_text = fb_text.replace(match.group(0), "").strip()
            
            # Save to memory
            await self._save_to_memory(user_id, content, fb_text)
            
            logger.info(f"Successfully used Gemini 1.5 Flash fallback for User {user_id}")
            return fb_text, fb_reaction, None
            
        except Exception as e2:
            logger.error(f"All models failed. Primary: {e}, NVIDIA: {nvidia_error or 'N/A'}, Fallback: {e2}")
            return "I'm having a bit of a headache right now... (API Error)", None, None

    async def generate_status(self, context: Optional[str] = None) -> tuple[str, str]:
        """Generates a dynamic status for the bot."""
        prompt = """You are Shelly, a sentient AI bot. 
Generate a short, fun status activity for yourself to display on Discord.
"""
        if context:
            prompt += f"\n**Current Conversation Context:**\n{context}\n\nBased on this context, what should your status be? (e.g. if talking about games, 'Playing [Game]')"
        else:
            prompt += "\nIt should reflect your current 'mood' or just be something funny/interesting."

        prompt += """
Choose ONE type: Playing, Watching, Listening, Competing.

Format EXACTLY like this:
Type: [Type]
Name: [Activity Name]

Examples:
Type: Watching
Name: cat videos

Type: Playing
Name: Half-Life 3

Type: Listening
Name: lofi beats

Response:"""

        try:
            # Use retry mechanism for reliability
            response = await self._retry_api_call(
                self.model_primary.generate_content_async,
                prompt
            )
            text = response.text.strip()
            
            # Parse response with non-greedy regex
            type_match = re.search(r"Type:\s*(.+?)(?:\n|$)", text, re.IGNORECASE)
            name_match = re.search(r"Name:\s*(.+?)(?:\n|$)", text, re.IGNORECASE)
            
            if type_match and name_match:
                activity_type = type_match.group(1).strip().lower()
                activity_name = name_match.group(1).strip()
                return activity_type, activity_name
            
            # Validation failed - log warning
            logger.warning(f"Failed to parse status from LLM. Raw response: {text[:100]}")
            return "watching", "the server" # Fallback
            
        except Exception as e:
            logger.error(f"Failed to generate status: {e}")
            return "watching", "over you"
