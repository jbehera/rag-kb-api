"""
Documents API endpoints for file upload, processing, and management.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query, Path, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from loguru import logger

from app.db.database import get_db
from app.middleware.auth import auth_service
from app.models.knowledge_base import KnowledgeBase, DataSource, Document, DocumentStatus
from app.schemas.knowledge_base import (
    DocumentResponse, DocumentUploadResponse, DocumentSyncRequest, DocumentSyncResponse,
    PaginatedResponse, ErrorResponse
)
from app.services.document_service import document_service


router = APIRouter()


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(..., description="Document file to upload"),
    data_source_id: str = Form(..., description="Data source ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Upload a document to a data source."""
    try:
        user_id = auth_service.get_current_user(request)

        
        # Verify data source ownership
        ds_result = await db.execute(
            select(DataSource)
            .options(selectinload(DataSource.knowledge_base))
            .where(
                DataSource.id == data_source_id,
                DataSource.is_active == True
            )
        )
        data_source = ds_result.scalar_one_or_none()
        
        if not data_source:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Data source not found"
            )
        
        # Verify ownership through knowledge base
        if data_source.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Upload document
        result = await document_service.upload_document(
            file=file,
            data_source_id=data_source_id,
            db=db
        )
        
        return DocumentUploadResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Document upload failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document upload failed"
        )


@router.post("/sync", response_model=DocumentSyncResponse)
async def sync_documents_to_vector_store(
    sync_request: DocumentSyncRequest,
    # knowledge_base_id: str = Query(..., description="Knowledge base ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Synchronize documents to vector store for search."""
    try:
        user_id = auth_service.get_current_user(request)
        knowledge_base_id = sync_request.knowledge_base_id
        
        # Verify knowledge base ownership
        kb_result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.user_id == user_id,
                KnowledgeBase.is_active == True
            )
        )
        if not kb_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Verify all documents belong to this knowledge base
        for doc_id in sync_request.document_ids:
            doc_result = await db.execute(
                select(Document)
                .join(DataSource)
                .where(
                    Document.id == doc_id,
                    DataSource.knowledge_base_id == knowledge_base_id
                )
            )
            if not doc_result.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Document {doc_id} not found in this knowledge base"
                )
        
        # Sync documents
        result = await document_service.sync_documents(
            document_ids=sync_request.document_ids,
            knowledge_base_id=knowledge_base_id,
            db=db
        )
        
        return DocumentSyncResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Document sync failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document synchronization failed"
        )


@router.get("/", response_model=PaginatedResponse)
async def list_documents(
    data_source_id: str = Query(..., description="Data source ID"),
    request: Request = None,
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[DocumentStatus] = Query(None, description="Filter by processing status"),
    file_type: Optional[str] = Query(None, description="Filter by file type"),
    search: Optional[str] = Query(None, description="Search by filename"),
    db: AsyncSession = Depends(get_db)
):
    """List documents in a data source."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify data source ownership
        ds_result = await db.execute(
            select(DataSource)
            .options(selectinload(DataSource.knowledge_base))
            .where(
                DataSource.id == data_source_id,
                DataSource.is_active == True
            )
        )
        data_source = ds_result.scalar_one_or_none()
        
        if not data_source:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Data source not found"
            )
        
        if data_source.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Build query
        query = select(Document).where(Document.data_source_id == data_source_id)
        
        # Add filters
        if status_filter:
            query = query.where(Document.status == status_filter)
        if file_type:
            query = query.where(Document.file_type == file_type)
        if search:
            query = query.where(Document.original_filename.ilike(f"%{search}%"))
        
        # Get total count
        count_query = select(func.count(Document.id)).where(Document.data_source_id == data_source_id)
        if status_filter:
            count_query = count_query.where(Document.status == status_filter)
        if file_type:
            count_query = count_query.where(Document.file_type == file_type)
        if search:
            count_query = count_query.where(Document.original_filename.ilike(f"%{search}%"))
        
        total_result = await db.execute(count_query)
        total = total_result.scalar()
        
        # Get paginated results
        offset = (page - 1) * size
        query = query.offset(offset).limit(size).order_by(Document.created_at.desc())
        
        result = await db.execute(query)
        documents = result.scalars().all()
        
        # Convert to response format
        doc_responses = [
            DocumentResponse(
                id=doc.id,
                filename=doc.filename,
                original_filename=doc.original_filename,
                file_type=doc.file_type,
                file_size=doc.file_size,
                data_source_id=doc.data_source_id,
                status=doc.status,
                processing_error=doc.processing_error,
                chunk_count=doc.chunk_count,
                metadata=doc.metadata,
                created_at=doc.created_at,
                updated_at=doc.updated_at
            )
            for doc in documents
        ]
        
        pages = (total + size - 1) // size
        
        return PaginatedResponse(
            items=doc_responses,
            total=total,
            page=page,
            size=size,
            pages=pages,
            has_next=page < pages,
            has_prev=page > 1
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to list documents: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve documents"
        )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: str = Path(..., description="Document ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific document."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get document with data source and knowledge base for ownership verification
        result = await db.execute(
            select(Document)
            .options(
                selectinload(Document.data_source).selectinload(DataSource.knowledge_base)
            )
            .where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        # Verify ownership
        if document.data_source.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        return DocumentResponse(
            id=document.id,
            filename=document.filename,
            original_filename=document.original_filename,
            file_type=document.file_type,
            file_size=document.file_size,
            data_source_id=document.data_source_id,
            status=document.status,
            processing_error=document.processing_error,
            chunk_count=document.chunk_count,
            metadata=document.metadata,
            created_at=document.created_at,
            updated_at=document.updated_at
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get document {document_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve document"
        )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str = Path(..., description="Document ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Delete a document and remove it from vector store."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get document with data source and knowledge base for ownership verification
        result = await db.execute(
            select(Document)
            .options(
                selectinload(Document.data_source).selectinload(DataSource.knowledge_base)
            )
            .where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        # Verify ownership
        if document.data_source.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Delete document
        await document_service.delete_document(
            document_id=document_id,
            knowledge_base_id=document.data_source.knowledge_base_id,
            db=db
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to delete document {document_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete document"
        )


@router.get("/{document_id}/status")
async def get_document_status(
    document_id: str = Path(..., description="Document ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Get document processing status."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get document with data source and knowledge base for ownership verification
        result = await db.execute(
            select(Document)
            .options(
                selectinload(Document.data_source).selectinload(DataSource.knowledge_base)
            )
            .where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        # Verify ownership
        if document.data_source.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        status_info = await document_service.get_document_status(document_id, db)
        
        if not status_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document status not found"
            )
        
        return status_info
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get document status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve document status"
        )


@router.post("/{document_id}/resync")
async def resync_document(
    document_id: str = Path(..., description="Document ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Re-synchronize a specific document to vector store."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get document with data source and knowledge base for ownership verification
        result = await db.execute(
            select(Document)
            .options(
                selectinload(Document.data_source).selectinload(DataSource.knowledge_base)
            )
            .where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
        
        # Verify ownership
        if document.data_source.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Re-sync document
        result = await document_service.sync_documents(
            document_ids=[document_id],
            knowledge_base_id=document.data_source.knowledge_base_id,
            db=db
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to resync document {document_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resync document"
        )


@router.get("/stats/processing")
async def get_processing_stats(
    request: Request,
    data_source_id: Optional[str] = Query(None, description="Filter by data source"),
    db: AsyncSession = Depends(get_db)
):
    """Get document processing statistics."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # If data source ID is provided, verify ownership
        if data_source_id:
            ds_result = await db.execute(
                select(DataSource)
                .options(selectinload(DataSource.knowledge_base))
                .where(
                    DataSource.id == data_source_id,
                    DataSource.is_active == True
                )
            )
            data_source = ds_result.scalar_one_or_none()
            
            if not data_source:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Data source not found"
                )
            
            if data_source.knowledge_base.user_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied"
                )
        
        # Get processing stats
        stats = await document_service.get_processing_stats(db)
        
        # If filtering by data source, get specific stats
        if data_source_id:
            # Get status counts for this data source
            status_result = await db.execute(
                select(Document.status, func.count(Document.id))
                .where(Document.data_source_id == data_source_id)
                .group_by(Document.status)
            )
            status_counts = {status.value: count for status, count in status_result.fetchall()}
            
            # Get file type counts
            type_result = await db.execute(
                select(Document.file_type, func.count(Document.id))
                .where(Document.data_source_id == data_source_id)
                .group_by(Document.file_type)
            )
            type_counts = dict(type_result.fetchall())
            
            # Get total storage size
            size_result = await db.execute(
                select(func.sum(Document.file_size))
                .where(Document.data_source_id == data_source_id)
            )
            total_size = size_result.scalar() or 0
            
            return {
                "data_source_id": data_source_id,
                "status_counts": status_counts,
                "file_type_counts": type_counts,
                "total_documents": sum(status_counts.values()),
                "total_storage_bytes": total_size,
                "total_storage_mb": round(total_size / (1024 * 1024), 2)
            }
        
        return stats
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get processing stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve processing statistics"
        )