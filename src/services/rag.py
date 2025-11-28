import os
import logging
import chromadb
from chromadb.utils import embedding_functions
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.schema import Document
from typing import List, Dict, Any, Optional
import asyncio
import time

logger = logging.getLogger(__name__)

class RAGService:
    def __init__(self, persist_directory: str = "./data/chroma") -> None:
        self.api_key = os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            raise ValueError("GOOGLE_API_KEY not found")

        # Initialize Embeddings
        self.embeddings = GoogleGenerativeAIEmbeddings(
            model="models/text-embedding-004", # Latest embedding model
            google_api_key=self.api_key
        )

        # Initialize ChromaDB
        chroma_api_key = os.getenv("CHROMA_API_KEY")
        chroma_tenant = os.getenv("CHROMA_TENANT")
        chroma_database = os.getenv("CHROMA_DATABASE")

        if chroma_api_key and chroma_tenant and chroma_database:
            logger.info("Connecting to ChromaDB Cloud...")
            self.chroma_client = chromadb.CloudClient(
                api_key=chroma_api_key,
                tenant=chroma_tenant,
                database=chroma_database
            )
        else:
            # Fallback to local or other methods if needed
            # For now, default to local if cloud params missing
            logger.info(f"Using local ChromaDB at {persist_directory}")
            self.chroma_client = chromadb.PersistentClient(path=persist_directory)
        
        # Create or get collection
        # We use a custom embedding function adapter for Chroma
        self.collection = self.chroma_client.get_or_create_collection(
            name="shelly_knowledge",
            metadata={"hnsw:space": "cosine"}
        )
        
        # Text Splitter
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )

    async def ingest_text(self, text: str, source: str) -> None:
        """Ingests raw text into the vector store."""
        docs = [Document(page_content=text, metadata={"source": source})]
        splits = self.text_splitter.split_documents(docs)
        
        ids = [f"{source}_{i}" for i in range(len(splits))]
        texts = [split.page_content for split in splits]
        metadatas = [split.metadata for split in splits]
        
        # Generate embeddings explicitly (Chroma's default is different)
        # Wrap in asyncio.to_thread to avoid blocking
        embeddings = await asyncio.to_thread(self.embeddings.embed_documents, texts)
        
        self.collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas
        )
        logger.info(f"Ingested {len(splits)} chunks from {source}")
    
    async def ingest_with_topic(
        self, 
        text: str, 
        source: str, 
        topic: str,
        added_by: str = "unknown"
    ) -> None:
        """Ingests text with topic tagging and metadata."""
        docs = [Document(
            page_content=text, 
            metadata={
                "source": source,
                "topic": topic,
                "added_by": added_by,
                "timestamp": time.time()
            }
        )]
        splits = self.text_splitter.split_documents(docs)
        
        ids = [f"{topic}_{source}_{i}" for i in range(len(splits))]
        texts = [split.page_content for split in splits]
        metadatas = [split.metadata for split in splits]
        
        # Generate embeddings
        embeddings = await asyncio.to_thread(self.embeddings.embed_documents, texts)
        
        self.collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas
        )
        logger.info(f"Ingested {len(splits)} chunks for topic '{topic}'")

    async def retrieve(self, query: str, k: int = 3) -> List[str]:
        """Retrieves relevant context for a query."""
        # Wrap in asyncio.to_thread to avoid blocking
        query_embedding = await asyncio.to_thread(self.embeddings.embed_query, query)
        
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=k
        )
        
        # Flatten results
        if results and results['documents']:
            return results['documents'][0]
        return []

    async def clear_knowledge(self) -> None:
        """Clears the knowledge base."""
        self.chroma_client.delete_collection("shelly_knowledge")
        self.collection = self.chroma_client.create_collection(
            name="shelly_knowledge",
            metadata={"hnsw:space": "cosine"}
        )
    
    async def list_topics(self) -> List[str]:
        """Lists all unique topics in the knowledge base."""
        try:
            # Get all items
            results = self.collection.get()
            
            if not results or not results.get('metadatas'):
                return []
            
            # Extract unique topics
            topics = set()
            for metadata in results['metadatas']:
                if metadata and 'topic' in metadata:
                    topics.add(metadata['topic'])
            
            return sorted(list(topics))
        except Exception as e:
            logger.error(f"Failed to list topics: {e}")
            return []
    
    async def list_knowledge_by_topic(self, topic: str) -> List[Dict[str, Any]]:
        """Lists all knowledge entries for a specific topic."""
        try:
            results = self.collection.get(
                where={"topic": topic}
            )
            
            if not results or not results.get('documents'):
                return []
            
            knowledge_items = []
            for i, doc in enumerate(results['documents']):
                metadata = results['metadatas'][i] if i < len(results['metadatas']) else {}
                knowledge_items.append({
                    "content": doc,
                    "source": metadata.get('source', 'unknown'),
                    "added_by": metadata.get('added_by', 'unknown'),
                    "timestamp": metadata.get('timestamp', 0)
                })
            
            return knowledge_items
        except Exception as e:
            logger.error(f"Failed to list knowledge for topic '{topic}': {e}")
            return []
    
    async def delete_by_topic(self, topic: str) -> int:
        """Deletes all knowledge for a specific topic."""
        try:
            # Get all IDs for this topic
            results = self.collection.get(
                where={"topic": topic}
            )
            
            if not results or not results.get('ids'):
                return 0
            
            ids_to_delete = results['ids']
            
            # Delete by IDs
            self.collection.delete(ids=ids_to_delete)
            
            logger.info(f"Deleted {len(ids_to_delete)} items for topic '{topic}'")
            return len(ids_to_delete)
        except Exception as e:
            logger.error(f"Failed to delete topic '{topic}': {e}")
            return 0
    
    async def search_by_metadata(self, filters: Dict[str, Any]) -> List[str]:
        """Search knowledge base by metadata filters."""
        try:
            results = self.collection.get(where=filters)
            
            if results and results.get('documents'):
                return results['documents']
            return []
        except Exception as e:
            logger.error(f"Failed to search by metadata: {e}")
            return []
