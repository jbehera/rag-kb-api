"""
Document processing service for handling file uploads, processing, and synchronization.
"""

import os
import hashlib
import uuid
import aiofiles
from pathlib import Path
from typing import List, Dict, Any, Optional
from fastapi import UploadFile, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from loguru import logger

from app.core.config import settings
from app.models.knowledge_base import Document, DocumentStatus, DocumentChunk
from app.services.vector_store import vector_store_service
from app.utils.text_processing import text_processor


class DocumentService:
    """
    Service for handling document operations including upload, processing, and synchronization.
    """
    
    def __init__(self):
        self.upload_dir = Path(settings.UPLOAD_DIR)
        self.max_file_size = settings.MAX_FILE_SIZE * 1024 * 1024  # Convert MB to bytes
        self.supported_types = settings.SUPPORTED_FILE_TYPES
        
        # Ensure upload directory exists
        self.upload_dir.mkdir(parents=True, exist_ok=True)
    
    def _generate_document_id(self) -> str:
        """Generate a unique document ID."""
        return str(uuid.uuid4())
    
    async def _validate_file(self, file: UploadFile):
        """
        Validate uploaded file.
        
        Args:
            file: The uploaded file
            
        Raises:
            HTTPException: If file is invalid
        """
        # Check file size
        if file.size and file.size > self.max_file_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size exceeds maximum allowed size of {settings.MAX_FILE_SIZE}MB"
            )
        
        # Check file type
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is required"
            )
        
        file_extension = Path(file.filename).suffix.lower().lstrip('.')
        if file_extension not in self.supported_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type. Supported types: {', '.join(self.supported_types)}"
            )
    
    async def upload_document(
        self,
        file: UploadFile,
        data_source_id: str,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Upload and store a document file.
        
        Args:
            file: The uploaded file
            data_source_id: ID of the data source
            db: Database session
            
        Returns:
            Dict[str, Any]: Upload result with document information
        """
        file_path = None
        
        try:
            # Validate file
            await self._validate_file(file)
            
            # Generate file hash and check for duplicates
            file_content = await file.read()
            file_hash = hashlib.sha256(file_content).hexdigest()
            
            # Check for existing document with same hash in the same data source
            existing_doc = await db.execute(
                select(Document).where(
                    Document.content_hash == file_hash,
                    Document.data_source_id == data_source_id
                )
            )
            existing = existing_doc.scalar_one_or_none()
            
            if existing:
                return {
                    "document_id": existing.id,
                    "filename": existing.filename,
                    "status": "duplicate",
                    "message": "Document already exists in this data source"
                }
            
            # Save file
            file_extension = Path(file.filename).suffix.lower().lstrip('.')
            document_id = self._generate_document_id()
            filename = f"{document_id}.{file_extension}"
            file_path = self.upload_dir / filename
            
            async with aiofiles.open(file_path, 'wb') as f:
                await f.write(file_content)
            
            # Create document record
            document = Document(
                id=document_id,
                filename=filename,
                original_filename=file.filename,
                file_path=str(file_path),
                file_type=file_extension,
                file_size=len(file_content),
                content_hash=file_hash,
                data_source_id=data_source_id,
                status=DocumentStatus.PENDING
            )
            
            db.add(document)
            await db.commit()
            await db.refresh(document)
            
            logger.info(f"✅ Document uploaded: {file.filename} -> {document_id}")
            
            return {
                "id": document_id,
                "filename": file.filename,
                "file_size": len(file_content),
                "status": "uploaded",
                "message": "Document uploaded successfully"
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"❌ Document upload failed: {e}")
            
            # Clean up file if it was created
            if file_path and file_path.exists():
                try:
                    file_path.unlink()
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup file: {cleanup_error}")
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Document upload failed: {str(e)}"
            )
    
    async def sync_documents(
        self,
        document_ids: List[str],
        knowledge_base_id: str,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Synchronize documents to vector store.
        
        Args:
            document_ids: List of document IDs to sync
            knowledge_base_id: Knowledge base ID
            db: Database session
            
        Returns:
            Dict[str, Any]: Synchronization results
        """
        try:
            results = []
            success_count = 0
            failed_count = 0
            
            for document_id in document_ids:
                try:
                    result = await self._sync_single_document(document_id, knowledge_base_id, db)
                    results.append(result)
                    
                    if result["status"] == "success":
                        success_count += 1
                    else:
                        failed_count += 1
                        
                except Exception as e:
                    logger.error(f"❌ Failed to sync document {document_id}: {e}")
                    results.append({
                        "document_id": document_id,
                        "status": "error",
                        "message": str(e)
                    })
                    failed_count += 1
            
            return {
                "success_count": success_count,
                "failed_count": failed_count,
                "results": results,
                "message": f"Sync completed: {success_count} success, {failed_count} failed"
            }
            
        except Exception as e:
            logger.error(f"❌ Document sync failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Document sync failed: {str(e)}"
            )
    
    async def _sync_single_document(
        self,
        document_id: str,
        knowledge_base_id: str,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Synchronize a single document to vector store.
        
        Args:
            document_id: Document ID to sync
            knowledge_base_id: Knowledge base ID
            db: Database session
            
        Returns:
            Dict[str, Any]: Sync result
        """
        try:
            # Get document
            result = await db.execute(
                select(Document).where(Document.id == document_id)
            )
            document = result.scalar_one_or_none()
            
            if not document:
                return {
                    "document_id": document_id,
                    "status": "error",
                    "message": "Document not found"
                }
            
            # Check if already processed
            if document.status == DocumentStatus.PROCESSED:
                return {
                    "document_id": document_id,
                    "status": "skipped",
                    "message": "Document already processed"
                }
            
            # Update status to processing
            await db.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(status=DocumentStatus.PROCESSING)
            )
            await db.commit()
            
            # Process document
            processed_content = await text_processor.process_file(
                document.file_path,
                document.file_type
            )
            
            # Create chunks
            chunks = text_processor.chunk_text(
                processed_content["content"],
                metadata={
                    "document_id": document_id,
                    "filename": document.original_filename,
                    "file_type": document.file_type,
                    **processed_content["metadata"]
                }
            )
            
            if not chunks:
                await db.execute(
                    update(Document)
                    .where(Document.id == document_id)
                    .values(
                        status=DocumentStatus.FAILED,
                        processing_error="No content chunks generated"
                    )
                )
                await db.commit()
                
                return {
                    "document_id": document_id,
                    "status": "error",
                    "message": "No content chunks generated"
                }
            
            # Remove existing chunks if any
            await db.execute(
                delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
            )
            
            # Store chunks in database
            for chunk_data in chunks:
                chunk = DocumentChunk(
                    document_id=document_id,
                    chunk_index=chunk_data["metadata"]["chunk_index"],
                    content=chunk_data["content"],
                    content_hash=hashlib.sha256(chunk_data["content"].encode()).hexdigest(),
                    token_count=chunk_data["metadata"]["token_count"],
                    metadata=chunk_data["metadata"]
                )
                db.add(chunk)
            
            # Add to vector store
            try:
                vector_ids = await vector_store_service.add_documents(
                    knowledge_base_id=knowledge_base_id,
                    document_id=document_id,
                    chunks=chunks
                )
            except Exception as vector_error:
                logger.error(f"Vector store error for document {document_id}: {vector_error}")
                # Still mark as processed if database chunks were created
                await db.execute(
                    update(Document)
                    .where(Document.id == document_id)
                    .values(
                        status=DocumentStatus.FAILED,
                        processing_error=f"Vector store error: {str(vector_error)}"
                    )
                )
                await db.commit()
                
                return {
                    "document_id": document_id,
                    "status": "error",
                    "message": f"Vector store synchronization failed: {str(vector_error)}"
                }
            
            # Update document status
            await db.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(
                    status=DocumentStatus.PROCESSED,
                    chunk_count=len(chunks),
                    processing_error=None
                )
            )
            await db.commit()
            
            logger.info(f"✅ Document synced successfully: {document_id}")
            
            return {
                "document_id": document_id,
                "status": "success",
                "chunks_created": len(chunks),
                "message": "Document synced successfully"
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to sync document {document_id}: {e}")
            
            # Update document status to failed
            try:
                await db.execute(
                    update(Document)
                    .where(Document.id == document_id)
                    .values(
                        status=DocumentStatus.FAILED,
                        processing_error=str(e)
                    )
                )
                await db.commit()
            except Exception as db_error:
                logger.error(f"❌ Failed to update document status: {db_error}")
            
            return {
                "document_id": document_id,
                "status": "error",
                "message": str(e)
            }
    
    async def delete_document(
        self,
        document_id: str,
        knowledge_base_id: str,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Delete a document and its associated data.
        
        Args:
            document_id: Document ID to delete
            knowledge_base_id: Knowledge base ID
            db: Database session
            
        Returns:
            Dict[str, Any]: Deletion result
        """
        try:
            # Get document
            result = await db.execute(
                select(Document).where(Document.id == document_id)
            )
            document = result.scalar_one_or_none()
            
            if not document:
                return {
                    "document_id": document_id,
                    "status": "error",
                    "message": "Document not found"
                }
            
            # Remove from vector store
            try:
                await vector_store_service.remove_document(knowledge_base_id, document_id)
            except Exception as e:
                logger.warning(f"Failed to remove document from vector store: {e}")
            
            # Delete chunks from database
            await db.execute(
                delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
            )
            
            # Delete document record
            await db.execute(
                delete(Document).where(Document.id == document_id)
            )
            
            # Delete file from filesystem
            try:
                file_path = Path(document.file_path)
                if file_path.exists():
                    file_path.unlink()
                    logger.info(f"Deleted file: {file_path}")
            except Exception as e:
                logger.warning(f"Failed to delete file {document.file_path}: {e}")
            
            await db.commit()
            
            logger.info(f"✅ Document deleted: {document_id}")
            
            return {
                "document_id": document_id,
                "status": "success",
                "message": "Document deleted successfully"
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to delete document {document_id}: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to delete document: {str(e)}"
            )
    
    async def get_document_status(self, document_id: str, db: AsyncSession) -> Optional[Dict[str, Any]]:
        """
        Get document processing status.
        
        Args:
            document_id: Document ID
            db: Database session
            
        Returns:
            Optional[Dict[str, Any]]: Document status information
        """
        try:
            result = await db.execute(
                select(Document).where(Document.id == document_id)
            )
            document = result.scalar_one_or_none()
            
            if not document:
                return None
            
            return {
                "document_id": document.id,
                "filename": document.original_filename,
                "status": document.status.value,
                "chunk_count": document.chunk_count,
                "processing_error": document.processing_error,
                "file_size": document.file_size,
                "file_type": document.file_type,
                "created_at": document.created_at.isoformat(),
                "updated_at": document.updated_at.isoformat()
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get document status for {document_id}: {e}")
            return None
    
    async def get_documents_by_data_source(
        self,
        data_source_id: str,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get documents for a data source.
        
        Args:
            data_source_id: Data source ID
            db: Database session
            skip: Number of documents to skip
            limit: Maximum number of documents to return
            
        Returns:
            List[Dict[str, Any]]: List of documents
        """
        try:
            result = await db.execute(
                select(Document)
                .where(Document.data_source_id == data_source_id)
                .offset(skip)
                .limit(limit)
                .order_by(Document.created_at.desc())
            )
            documents = result.scalars().all()
            
            return [
                {
                    "id": doc.id,
                    "filename": doc.original_filename,
                    "file_type": doc.file_type,
                    "file_size": doc.file_size,
                    "status": doc.status.value,
                    "chunk_count": doc.chunk_count,
                    "processing_error": doc.processing_error,
                    "created_at": doc.created_at.isoformat(),
                    "updated_at": doc.updated_at.isoformat()
                }
                for doc in documents
            ]
            
        except Exception as e:
            logger.error(f"❌ Failed to get documents for data source {data_source_id}: {e}")
            return []
    
    async def get_processing_stats(self, db: AsyncSession) -> Dict[str, Any]:
        """
        Get document processing statistics.
        
        Args:
            db: Database session
            
        Returns:
            Dict[str, Any]: Processing statistics
        """
        try:
            # Get status counts
            status_result = await db.execute(
                select(Document.status, db.func.count(Document.id))
                .group_by(Document.status)
            )
            status_counts = dict(status_result.fetchall())
            
            # Get file type counts
            type_result = await db.execute(
                select(Document.file_type, db.func.count(Document.id))
                .group_by(Document.file_type)
            )
            type_counts = dict(type_result.fetchall())
            
            # Get total storage size
            size_result = await db.execute(
                select(db.func.sum(Document.file_size))
            )
            total_size = size_result.scalar() or 0
            
            return {
                "status_counts": {status.value: count for status, count in status_counts.items()},
                "file_type_counts": type_counts,
                "total_documents": sum(status_counts.values()),
                "total_storage_bytes": total_size,
                "total_storage_mb": round(total_size / (1024 * 1024), 2)
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get processing stats: {e}")
            return {
                "status_counts": {},
                "file_type_counts": {},
                "total_documents": 0,
                "total_storage_bytes": 0,
                "total_storage_mb": 0
            }


# Global document service instance
document_service = DocumentService()