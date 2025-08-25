"""
Knowledge Base API endpoints.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, join
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.models.knowledge_base import KnowledgeBase, DataSource, Document
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    KnowledgeBaseResponse,
    KnowledgeBaseStats,
    PaginationParams,
    PaginatedResponse
)
from app.middleware.auth import auth_service
from app.services.vector_store import vector_store_service

router = APIRouter()


@router.post("/", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    kb_data: KnowledgeBaseCreate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Create a new knowledge base."""
    user_id = auth_service.get_current_user(request)
    
    try:
        # Check for duplicate name for this user
        existing = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.name == kb_data.name,
                KnowledgeBase.user_id == user_id
            )
        )
        
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Knowledge base with this name already exists"
            )
        
        # Create knowledge base
        kb = KnowledgeBase(
            name=kb_data.name,
            description=kb_data.description,
            user_id=user_id
        )
        
        db.add(kb)
        await db.commit()
        await db.refresh(kb)
        
        # Create vector collection
        await vector_store_service.create_collection(
            knowledge_base_id=kb.id,
            metadata={
                "name": kb.name,
                "user_id": user_id,
                "created_at": kb.created_at.isoformat()
            }
        )
        
        return KnowledgeBaseResponse.model_validate(kb)
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create knowledge base: {str(e)}"
        )


@router.get("/", response_model=List[KnowledgeBaseResponse])
async def get_knowledge_bases(
    request: Request,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get knowledge bases for the current user."""
    user_id = auth_service.get_current_user(request)
    
    try:
        query = select(KnowledgeBase).where(
            KnowledgeBase.user_id == user_id,
            KnowledgeBase.is_active == True
        )
        
        if search:
            query = query.where(
                KnowledgeBase.name.ilike(f"%{search}%")
            )
        
        query = query.offset(skip).limit(limit).order_by(KnowledgeBase.updated_at.desc())
        
        result = await db.execute(query)
        knowledge_bases = result.scalars().all()
        
        # Add counts
        kb_responses = []
        for kb in knowledge_bases:
            # Count data sources
            ds_count_result = await db.execute(
                select(func.count(DataSource.id)).where(
                    DataSource.knowledge_base_id == kb.id,
                    DataSource.is_active == True
                )
            )
            ds_count = ds_count_result.scalar()
            
            # Count documents
            doc_count_result = await db.execute(
                select(func.count(Document.id)).select_from(
                    join(Document, DataSource, Document.data_source_id == DataSource.id)
                ).where(DataSource.knowledge_base_id == kb.id)
            )
            doc_count = doc_count_result.scalar()
            
            kb_response = KnowledgeBaseResponse.model_validate(kb).dict()
            kb_response["data_sources_count"] = ds_count
            kb_response["documents_count"] = doc_count
            kb_responses.append(kb_response)
        
        return kb_responses
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get knowledge bases: {str(e)}"
        )

@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    kb_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific knowledge base."""
    user_id = auth_service.get_current_user(request)
    
    try:
        result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.user_id == user_id
            )
        )
        
        kb = result.scalar_one_or_none()
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Add counts
        ds_count = await db.execute(
            select(func.count(DataSource.id)).where(
                DataSource.knowledge_base_id == kb.id,
                DataSource.is_active == True
            )
        )
        
        doc_count = await db.execute(
            select(func.count(Document.id)).select_from(
                Document.join(DataSource, Document.data_source_id == DataSource.id)
            ).where(DataSource.knowledge_base_id == kb.id)
        )
        
        kb_response = KnowledgeBaseResponse.model_validate(kb)
        kb_response.data_sources_count = ds_count.scalar()
        kb_response.documents_count = doc_count.scalar()
        
        return kb_response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get knowledge base: {str(e)}"
        )


@router.put("/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    kb_id: str,
    kb_data: KnowledgeBaseUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Update a knowledge base."""
    user_id = auth_service.get_current_user(request)
    
    try:
        # Get existing knowledge base
        result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.user_id == user_id
            )
        )
        
        kb = result.scalar_one_or_none()
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Check for name conflicts if name is being updated
        if kb_data.name and kb_data.name != kb.name:
            existing = await db.execute(
                select(KnowledgeBase).where(
                    KnowledgeBase.name == kb_data.name,
                    KnowledgeBase.user_id == user_id,
                    KnowledgeBase.id != kb_id
                )
            )
            
            if existing.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Knowledge base with this name already exists"
                )
        
        # Update fields
        update_data = {}
        if kb_data.name is not None:
            update_data["name"] = kb_data.name
        if kb_data.description is not None:
            update_data["description"] = kb_data.description
        if kb_data.is_active is not None:
            update_data["is_active"] = kb_data.is_active
        
        if update_data:
            await db.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.id == kb_id)
                .values(**update_data)
            )
            
            await db.commit()
            await db.refresh(kb)
        
        return KnowledgeBaseResponse.model_validate(kb)
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update knowledge base: {str(e)}"
        )


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base(
    kb_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Delete a knowledge base and all associated data."""
    user_id = auth_service.get_current_user(request)
    
    try:
        # Get knowledge base
        result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.user_id == user_id
            )
        )
        
        kb = result.scalar_one_or_none()
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Delete vector collection
        try:
            await vector_store_service.delete_collection(kb_id)
        except Exception as e:
            # Log warning but continue with deletion
            print(f"Warning: Failed to delete vector collection: {e}")
        
        # Delete knowledge base (cascade will handle related data)
        await db.execute(
            delete(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        )
        
        await db.commit()
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete knowledge base: {str(e)}"
        )


@router.get("/{kb_id}/stats", response_model=KnowledgeBaseStats)
async def get_knowledge_base_stats(
    kb_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Get detailed statistics for a knowledge base."""
    user_id = auth_service.get_current_user(request)
    
    try:
        # Verify ownership
        result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.user_id == user_id
            )
        )
        
        kb = result.scalar_one_or_none()
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Get document count
        doc_count_result = await db.execute(
            select(func.count(Document.id)).select_from(
                Document.join(DataSource, Document.data_source_id == DataSource.id)
            ).where(DataSource.knowledge_base_id == kb_id)
        )
        total_documents = doc_count_result.scalar()
        
        # Get categories
        categories_result = await db.execute(
            select(DataSource.category, func.count(Document.id)).select_from(
                DataSource.join(Document, DataSource.id == Document.data_source_id, isouter=True)
            ).where(DataSource.knowledge_base_id == kb_id)
            .group_by(DataSource.category)
        )
        categories = dict(categories_result.fetchall())
        
        # Get file types
        file_types_result = await db.execute(
            select(Document.file_type, func.count(Document.id)).select_from(
                Document.join(DataSource, Document.data_source_id == DataSource.id)
            ).where(DataSource.knowledge_base_id == kb_id)
            .group_by(Document.file_type)
        )
        file_types = dict(file_types_result.fetchall())
        
        # Get processing status
        status_result = await db.execute(
            select(Document.status, func.count(Document.id)).select_from(
                Document.join(DataSource, Document.data_source_id == DataSource.id)
            ).where(DataSource.knowledge_base_id == kb_id)
            .group_by(Document.status)
        )
        processing_status = {status.value: count for status, count in status_result.fetchall()}
        
        # Get storage size
        size_result = await db.execute(
            select(func.sum(Document.file_size)).select_from(
                Document.join(DataSource, Document.data_source_id == DataSource.id)
            ).where(DataSource.knowledge_base_id == kb_id)
        )
        storage_size = size_result.scalar() or 0
        
        # Get chunk count from vector store
        vector_stats = await vector_store_service.get_collection_stats(kb_id)
        total_chunks = vector_stats.get("total_chunks", 0)
        
        return KnowledgeBaseStats(
            knowledge_base_id=kb_id,
            total_documents=total_documents,
            total_chunks=total_chunks,
            categories=categories,
            file_types=file_types,
            processing_status=processing_status,
            storage_size=storage_size,
            last_updated=kb.updated_at
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get knowledge base stats: {str(e)}"
        )