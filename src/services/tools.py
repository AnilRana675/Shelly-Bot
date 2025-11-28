import logging
import aiohttp
import re
import urllib.parse
from typing import Optional
from src.config import IMAGE_GENERATION_TIMEOUT, WEB_SEARCH_TIMEOUT, WEB_SEARCH_MAX_RESULTS

logger = logging.getLogger(__name__)

class ToolsService:
    def __init__(self) -> None:
        pass

    async def generate_image(self, prompt: str) -> Optional[bytes]:
        """Generates an image using Pollinations.ai."""
        encoded_prompt = urllib.parse.quote(prompt)
        url = f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        
        try:
            logger.info(f"Generating image for: {prompt}")
            # Add timeout
            timeout = aiohttp.ClientTimeout(total=IMAGE_GENERATION_TIMEOUT)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        return await resp.read()
                    else:
                        logger.error(f"Image generation failed: {resp.status}")
                        return None
        except Exception as e:
            logger.error(f"Image generation error: {e}")
            return None

    async def web_search(self, query: str, max_results: int = WEB_SEARCH_MAX_RESULTS) -> str:
        """Performs a web search using DuckDuckGo (Direct HTML Scrape)."""
        try:
            logger.info(f"Searching web for: {query}")
            url = "https://html.duckduckgo.com/html/"
            data = {"q": query}
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }

            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=WEB_SEARCH_TIMEOUT)) as session:
                logger.info(f"Sending POST request to {url}...")
                async with session.post(url, data=data, headers=headers) as resp:
                    logger.info(f"Received response: {resp.status}")
                    if resp.status == 200:
                        html = await resp.text()
                        logger.info(f"HTML content length: {len(html)}")
                        
                        formatted_results = []
                        
                        # 1. Try to extract Zero Click Info (ZCI) - Instant Answer
                        # Look for <div class="zci__result ..."> or similar
                        zci_match = re.search(r'<div[^>]*class="zci__result[^"]*"[^>]*>(.*?)</div>', html, re.DOTALL)
                        if zci_match:
                            zci_content = zci_match.group(1)
                            # Clean HTML
                            zci_text = re.sub(r'<[^>]+>', '', zci_content).strip()
                            if zci_text:
                                formatted_results.append(f"**Instant Answer**: {zci_text}\n")
                                logger.info(f"Found ZCI: {zci_text[:50]}...")

                        # 2. Split by result blocks for standard results
                        # Try multiple common class names for robustness
                        results_blocks = html.split('class="result results_links')
                        if len(results_blocks) <= 1:
                             results_blocks = html.split('class="result') # Fallback to simpler class
                        
                        for block in results_blocks[1:]: # Skip first split (header)
                            # Extract Title & URL
                            # Try multiple regex patterns for robustness
                            link_match = re.search(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block)
                            if not link_match:
                                link_match = re.search(r'<a[^>]*href="([^"]+)"[^>]*class="result__a"[^>]*>(.*?)</a>', block)
                            
                            if not link_match:
                                continue
                                
                            href = link_match.group(1)
                            title = link_match.group(2)
                            
                            # Extract Snippet
                            snippet_match = re.search(r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>', block)
                            snippet = snippet_match.group(1) if snippet_match else "No description available."
                            
                            # Clean HTML tags
                            title = re.sub(r'<[^>]+>', '', title)
                            snippet = re.sub(r'<[^>]+>', '', snippet)
                            
                            formatted_results.append(f"- **{title}**: {snippet} ({href})")
                            
                            if len(formatted_results) >= max_results + 1: # +1 for ZCI
                                break
                        
                        if not formatted_results:
                            logger.warning("No results found via block parsing.")
                            return "No results found."
                        
                        result_str = "\n".join(formatted_results)
                        logger.info(f"Found {len(formatted_results)} results.")
                        return result_str
                    else:
                        logger.error(f"DuckDuckGo returned status {resp.status}")
                        return f"Error: DuckDuckGo returned status {resp.status}"

        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return f"Error performing search: {e}"
