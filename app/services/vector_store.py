"""
Vector store service using ChromaDB for document embeddings and similarity search.
"""

import hashlib
import uuid
from typing import List, Dict, Any, Optional, Tuple
from sentence_transformers import SentenceTransformer
import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils import embedding_functions
from loguru import logger

from app.core.config import settings
from app.utils.text_processing import TextProcessor


class VectorStoreService:
    """
    Service for managing vector embeddings and similarity search using ChromaDB.
    """
    
    def __init__(self):
        self.client: Optional[chromadb.ClientAPI] = None
        self.embedding_model: Optional[SentenceTransformer] = None
        self.text_processor = TextProcessor()
        self._initialized = False
    
    async def initialize(self):
        """Initialize the vector store service."""
        try:
            # Initialize ChromaDB client
            self.client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_DIRECTORY,
                settings=ChromaSettings(
                    anonymized_telemetry=False,
                    allow_reset=True
                )
            )
            
            # Initialize embedding model
            self.embedding_model = SentenceTransformer(
                settings.EMBEDDING_MODEL,
                device=settings.EMBEDDING_DEVICE
            )
            
            self._initialized = True
            logger.info(f"✅ Vector store initialized with model: {settings.EMBEDDING_MODEL}")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize vector store: {e}")
            raise
    
    async def cleanup(self):
        """Cleanup vector store resources."""
        try:
            if self.client:
                # ChromaDB doesn't need explicit cleanup
                self.client = None
            self._initialized = False
            logger.info("✅ Vector store cleanup completed")
        except Exception as e:
            logger.error(f"❌ Vector store cleanup error: {e}")
    
    def _ensure_initialized(self):
        """Ensure the service is initialized."""
        if not self._initialized:
            raise RuntimeError("Vector store service not initialized")
    
    def _get_collection_name(self, knowledge_base_id: str) -> str:
        """
        Get collection name for a knowledge base.
        
        Args:
            knowledge_base_id: The knowledge base ID
            
        Returns:
            str: Collection name
        """
        return f"kb_{knowledge_base_id.replace('-', '_')}"
    
    async def create_collection(self, knowledge_base_id: str, metadata: Optional[Dict] = None) -> str:
        """
        Create a collection for a knowledge base.
        
        Args:
            knowledge_base_id: The knowledge base ID
            metadata: Optional collection metadata
            
        Returns:
            str: Collection name
        """
        self._ensure_initialized()
        
        try:
            collection_name = self._get_collection_name(knowledge_base_id)
            
            # Create collection with embedding function
            collection = self.client.create_collection(
                name=collection_name,
                metadata=metadata or {},
                embedding_function=embedding_functions.SentenceTransformerEmbeddingFunction(
                    model_name=settings.EMBEDDING_MODEL,
                    device=settings.EMBEDDING_DEVICE
                )
            )
            
            logger.info(f"✅ Created vector collection: {collection_name}")
            return collection_name
            
        except Exception as e:
            logger.error(f"❌ Failed to create collection for KB {knowledge_base_id}: {e}")
            raise
    
    async def delete_collection(self, knowledge_base_id: str):
        """
        Delete a collection for a knowledge base.
        
        Args:
            knowledge_base_id: The knowledge base ID
        """
        self._ensure_initialized()
        
        try:
            collection_name = self._get_collection_name(knowledge_base_id)
            self.client.delete_collection(name=collection_name)
            logger.info(f"✅ Deleted vector collection: {collection_name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to delete collection for KB {knowledge_base_id}: {e}")
            raise
    
    async def add_documents(
        self,
        knowledge_base_id: str,
        document_id: str,
        chunks: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Add document chunks to the vector store.
        
        Args:
            knowledge_base_id: The knowledge base ID
            document_id: The document ID
            chunks: List of text chunks with metadata
            
        Returns:
            List[str]: List of vector IDs
        """
        self._ensure_initialized()
        
        try:
            collection_name = self._get_collection_name(knowledge_base_id)
            collection = self.client.get_collection(name=collection_name)
            
            # Prepare data for ChromaDB
            texts = []
            metadatas = []
            ids = []
            
            for i, chunk in enumerate(chunks):
                chunk_id = f"{document_id}_chunk_{i}"
                chunk_text = chunk.get("content", "")
                
                texts.append(chunk_text)
                ids.append(chunk_id)
                metadatas.append({
                    "document_id": document_id,
                    "chunk_index": i,
                    "content_hash": hashlib.sha256(chunk_text.encode()).hexdigest(),
                    **chunk.get("metadata", {})
                })
            
            # Add to collection
            collection.add(
                documents=texts,
                metadatas=metadatas,
                ids=ids
            )
            
            logger.info(f"✅ Added {len(chunks)} chunks for document {document_id}")
            return ids
            
        except Exception as e:
            logger.error(f"❌ Failed to add documents to vector store: {e}")
            raise
    
    async def remove_document(self, knowledge_base_id: str, document_id: str):
        """
        Remove all chunks for a document from the vector store.
        
        Args:
            knowledge_base_id: The knowledge base ID
            document_id: The document ID
        """
        self._ensure_initialized()
        
        try:
            collection_name = self._get_collection_name(knowledge_base_id)
            collection = self.client.get_collection(name=collection_name)
            
            # Query for all chunks belonging to this document
            results = collection.get(
                where={"document_id": document_id}
            )
            
            if results["ids"]:
                collection.delete(ids=results["ids"])
                logger.info(f"✅ Removed {len(results['ids'])} chunks for document {document_id}")
            else:
                logger.info(f"No chunks found for document {document_id}")
                
        except Exception as e:
            logger.error(f"❌ Failed to remove document from vector store: {e}")
            raise
    
    async def similarity_search(
        self,
        knowledge_base_id: str,
        query: str,
        top_k: int = 5,
        filter_metadata: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        """
        Perform similarity search in the knowledge base.
        
        Args:
            knowledge_base_id: The knowledge base ID
            query: Search query
            top_k: Number of results to return
            filter_metadata: Optional metadata filters
            
        Returns:
            List[Dict[str, Any]]: Search results with content, metadata, and scores
        """
        self._ensure_initialized()
        
        try:
            collection_name = self._get_collection_name(knowledge_base_id)
            collection = self.client.get_collection(name=collection_name)
            
            # Perform similarity search
            results = collection.query(
                query_texts=[query],
                n_results=top_k,
                where=filter_metadata
            )
            
            # Format results
            search_results = []
            if results["documents"] and results["documents"][0]:
                for i, doc in enumerate(results["documents"][0]):
                    search_results.append({
                        "content": doc,
                        "score": 1 - results["distances"][0][i],  # Convert distance to similarity
                        "metadata": results["metadatas"][0][i] if results["metadatas"][0] else {},
                        "id": results["ids"][0][i]
                    })
            
            logger.info(f"✅ Found {len(search_results)} results for query in KB {knowledge_base_id}")
            return search_results
            
        except Exception as e:
            logger.error(f"❌ Similarity search failed: {e}")
            raise
    
    async def get_collection_stats(self, knowledge_base_id: str) -> Dict[str, Any]:
        """
        Get statistics for a knowledge base collection.
        
        Args:
            knowledge_base_id: The knowledge base ID
            
        Returns:
            Dict[str, Any]: Collection statistics
        """
        self._ensure_initialized()
        
        try:
            collection_name = self._get_collection_name(knowledge_base_id)
            collection = self.client.get_collection(name=collection_name)
            
            # Get collection count
            count = collection.count()
            
            # Get sample of metadata to analyze
            sample_results = collection.get(limit=100)
            
            # Analyze metadata
            categories = {}
            document_counts = {}
            
            if sample_results["metadatas"]:
                for metadata in sample_results["metadatas"]:
                    # Count categories
                    category = metadata.get("category", "unknown")
                    categories[category] = categories.get(category, 0) + 1
                    
                    # Count documents
                    doc_id = metadata.get("document_id", "unknown")
                    document_counts[doc_id] = document_counts.get(doc_id, 0) + 1
            
            return {
                "total_chunks": count,
                "unique_documents": len(document_counts),
                "categories": categories,
                "collection_name": collection_name
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get collection stats: {e}")
            return {
                "total_chunks": 0,
                "unique_documents": 0,
                "categories": {},
                "collection_name": None,
                "error": str(e)
            }
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the vector store.
        
        Returns:
            Dict[str, Any]: Health check results
        """
        try:
            if not self._initialized:
                return {
                    "status": "unhealthy",
                    "message": "Vector store not initialized"
                }
            
            # Test basic operations
            test_collection_name = "health_check_test"
            
            # Try to create a temporary collection
            try:
                collection = self.client.create_collection(
                    name=test_collection_name,
                    embedding_function=embedding_functions.SentenceTransformerEmbeddingFunction(
                        model_name=settings.EMBEDDING_MODEL,
                        device=settings.EMBEDDING_DEVICE
                    )
                )
                
                # Test adding and querying
                collection.add(
                    documents=["This is a test document"],
                    metadatas=[{"test": True}],
                    ids=["test_id"]
                )
                
                results = collection.query(
                    query_texts=["test query"],
                    n_results=1
                )
                
                # Clean up
                self.client.delete_collection(name=test_collection_name)
                
                return {
                    "status": "healthy",
                    "message": "Vector store is functioning properly",
                    "embedding_model": settings.EMBEDDING_MODEL,
                    "device": settings.EMBEDDING_DEVICE
                }
                
            except Exception as e:
                logger.error(f"Vector store health check failed: {e}")
                return {
                    "status": "unhealthy",
                    "message": f"Health check failed: {str(e)}"
                }
                
        except Exception as e:
            logger.error(f"Vector store health check error: {e}")
            return {
                "status": "unhealthy",
                "message": f"Health check error: {str(e)}"
            }


# Global vector store service instance
vector_store_service = VectorStoreService()