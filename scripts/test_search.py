import aiohttp
import asyncio
import re

async def test_direct_scrape():
    print("Testing Direct Scraping...")
    url = "https://html.duckduckgo.com/html/"
    data = {"q": "python programming"}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=data, headers=headers) as resp:
                print(f"Status: {resp.status}")
                if resp.status == 200:
                    html = await resp.text()
                    # Regex to match: <a ... class="result__a" ... href="...">Title</a>
                    # The attributes can be in any order, but usually class and href are there.
                    # We'll use a slightly more robust pattern.
                    titles = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html)
                    
                    if titles:
                        print("✅ Direct Scrape Successful!")
                        for href, title in titles[:3]:
                            print(f"- {title}: {href}")
                    else:
                        print("❌ No results found via regex.")
                        with open("debug_search.html", "w", encoding="utf-8") as f:
                            f.write(html)
                        print("Saved HTML to debug_search.html")
                else:
                    print("❌ HTTP Error")
    except Exception as e:
        print(f"❌ Scrape Failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_direct_scrape())
