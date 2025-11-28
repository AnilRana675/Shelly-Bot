import asyncio
import os
from dotenv import load_dotenv
from src.services.rag import RAGService

load_dotenv()

async def main():
    print("--- Clearing RAG Knowledge Base ---")
    try:
        rag = RAGService()
        await rag.clear_knowledge()
        print("✅ Successfully cleared 'shelly_knowledge' collection.")
        print("The bot will no longer reference the README.md.")
    except Exception as e:
        print(f"❌ Error clearing knowledge: {e}")

if __name__ == "__main__":
    asyncio.run(main())
