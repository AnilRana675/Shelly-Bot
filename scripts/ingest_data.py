import asyncio
import os
from dotenv import load_dotenv
from src.services.rag import RAGService

load_dotenv()

async def main():
    print("Initializing RAG Service...")
    rag = RAGService()
    
    # Ingest README.md as a test
    print("Ingesting README.md...")
    try:
        with open("README.md", "r", encoding="utf-8") as f:
            text = f.read()
            await rag.ingest_text(text, source="README.md")
        print("Ingestion complete!")
    except Exception as e:
        print(f"Error ingesting: {e}")

    # Test Retrieval
    print("\nTesting Retrieval...")
    query = "What is Shelly?"
    results = await rag.retrieve(query)
    print(f"Query: {query}")
    print(f"Results: {results}")

if __name__ == "__main__":
    asyncio.run(main())
