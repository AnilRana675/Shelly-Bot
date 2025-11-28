import asyncio
import os
from dotenv import load_dotenv
import chromadb

load_dotenv()

def main():
    print("--- Checking ChromaDB Status ---")
    
    # 1. Connect
    chroma_api_key = os.getenv("CHROMA_API_KEY")
    chroma_tenant = os.getenv("CHROMA_TENANT")
    chroma_database = os.getenv("CHROMA_DATABASE")
    
    client = None
    if chroma_api_key and chroma_tenant and chroma_database:
        print(f"Connecting to Chroma Cloud (Tenant: {chroma_tenant})...")
        client = chromadb.CloudClient(
            api_key=chroma_api_key,
            tenant=chroma_tenant,
            database=chroma_database
        )
    else:
        print("Connecting to Local ChromaDB...")
        client = chromadb.PersistentClient(path="./data/chroma")

    # 2. Inspect Collection
    try:
        collection = client.get_collection("shelly_knowledge")
        count = collection.count()
        print(f"\n✅ Collection 'shelly_knowledge' found.")
        print(f"📊 Total Documents: {count}")
        
        if count > 0:
            print("\n--- Sample Document ---")
            # Get the first item
            result = collection.get(limit=1)
            print(f"ID: {result['ids'][0]}")
            print(f"Metadata: {result['metadatas'][0]}")
            print(f"Content (First 100 chars): {result['documents'][0][:100]}...")
        else:
            print("\n⚠️ Collection is empty!")
            
    except Exception as e:
        print(f"\n❌ Error accessing collection: {e}")
        print("Did you run 'python -m scripts.ingest_data' yet?")

if __name__ == "__main__":
    main()
