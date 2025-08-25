"""
Data Sources API endpoints.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func
from sqlalchemy.orm import selectinload
from loguru import logger

from app.db.database import get_db
from app.middleware.auth import auth_service
from app.models.knowledge_base import KnowledgeBase, DataSource, Document
from app.schemas.knowledge_base import (
    DataSourceCreate, DataSourceUpdate, DataSourceResponse,
    PaginatedResponse, ErrorResponse
)


# router = APIRouter(prefix="/data-sources", tags=["Data Sources"])
router = APIRouter()


@router.post("/", response_model=DataSourceResponse, status_code=status.HTTP_201_CREATED)
async def create_data_source(
    data_source_data: DataSourceCreate,
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Create a new data source within a knowledge base."""
    try:
        user_id = auth_service.get_current_user(request)
        knowledge_base_id = data_source_data.knowledge_base_id
        
        # Verify knowledge base ownership
        kb_result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.user_id == user_id,
                KnowledgeBase.is_active == True
            )
        )
        kb = kb_result.scalar_one_or_none()
        
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Check for duplicate data source name within the knowledge base
        existing = await db.execute(
            select(DataSource).where(
                DataSource.knowledge_base_id == knowledge_base_id,
                DataSource.name == data_source_data.name,
                DataSource.is_active == True
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Data source with this name already exists in this knowledge base"
            )
        
        # Create data source
        ds = DataSource(
            name=data_source_data.name,
            category=data_source_data.category,
            description=data_source_data.description,
            knowledge_base_id=knowledge_base_id
        )
        
        db.add(ds)
        await db.commit()
        await db.refresh(ds)

        # Get document count for the new data source (should be 0)
        doc_count_result = await db.execute(
            select(func.count(Document.id)).where(
                Document.data_source_id == ds.id
            )
        )
        doc_count = doc_count_result.scalar()
        
        logger.info(f"✅ Data source created: {ds.id} in KB {knowledge_base_id}")
        
        return DataSourceResponse(
            id=ds.id,
            name=ds.name,
            category=ds.category,
            description=ds.description,
            knowledge_base_id=ds.knowledge_base_id,
            is_active=ds.is_active,
            created_at=ds.created_at,
            updated_at=ds.updated_at,
            documents_count=doc_count
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to create data source: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create data source"
        )


@router.delete("/{data_source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_data_source(
    data_source_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Delete a data source (soft delete)."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get data source with knowledge base for ownership verification
        result = await db.execute(
            select(DataSource)
            .options(selectinload(DataSource.knowledge_base))
            .where(
                DataSource.id == data_source_id,
                DataSource.is_active == True
            )
        )
        ds = result.scalar_one_or_none()
        
        if not ds:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Data source not found"
            )
        
        # Verify ownership
        if ds.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Soft delete data source
        await db.execute(
            update(DataSource)
            .where(DataSource.id == data_source_id)
            .values(is_active=False)
        )
        
        await db.commit()
        
        logger.info(f"✅ Data source deleted: {data_source_id}")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to delete data source {data_source_id}: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete data source"
        )


@router.get("/{data_source_id}/categories", response_model=List[str])
async def get_available_categories(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Get all available categories across user's data sources."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get distinct categories from user's data sources
        result = await db.execute(
            select(DataSource.category.distinct()).where(
                DataSource.knowledge_base_id.in_(
                    select(KnowledgeBase.id).where(
                        KnowledgeBase.user_id == user_id,
                        KnowledgeBase.is_active == True
                    )
                ),
                DataSource.is_active == True,
                DataSource.category.is_not(None)
            ).order_by(DataSource.category)
        )
        
        categories = [row[0] for row in result.fetchall() if row[0]]
        
        return categories
        
    except Exception as e:
        logger.error(f"❌ Failed to get categories: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve categories"
        )
        
    except HTTPException:
        raise


@router.get("/", response_model=PaginatedResponse)
async def list_data_sources(
    knowledge_base_id: str = Query(..., description="Knowledge base ID"),
    request: Request = None,
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Items per page"),
    category: Optional[str] = Query(None, description="Filter by category"),
    search: Optional[str] = Query(None, description="Search by name"),
    db: AsyncSession = Depends(get_db)
):
    """List data sources for a knowledge base."""
    try:
        user_id = auth_service.get_current_user(request)
        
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
        
        # Build query
        query = select(DataSource).where(
            DataSource.knowledge_base_id == knowledge_base_id,
            DataSource.is_active == True
        )
        
        # Add filters
        if category:
            query = query.where(DataSource.category.ilike(f"%{category}%"))
        if search:
            query = query.where(DataSource.name.ilike(f"%{search}%"))
        
        # Get total count
        count_query = select(func.count(DataSource.id)).where(
            DataSource.knowledge_base_id == knowledge_base_id,
            DataSource.is_active == True
        )
        if category:
            count_query = count_query.where(DataSource.category.ilike(f"%{category}%"))
        if search:
            count_query = count_query.where(DataSource.name.ilike(f"%{search}%"))
        
        total_result = await db.execute(count_query)
        total = total_result.scalar()
        
        # Get paginated results
        offset = (page - 1) * size
        query = query.offset(offset).limit(size).order_by(DataSource.created_at.desc())
        
        result = await db.execute(query)
        data_sources = result.scalars().all()
        
        # Get document count for each data source
        ds_responses = []
        for ds in data_sources:
            doc_count_result = await db.execute(
                select(func.count(Document.id)).where(
                    Document.data_source_id == ds.id
                )
            )
            doc_count = doc_count_result.scalar()
            
            ds_responses.append(DataSourceResponse(
                id=ds.id,
                name=ds.name,
                category=ds.category,
                description=ds.description,
                knowledge_base_id=ds.knowledge_base_id,
                is_active=ds.is_active,
                created_at=ds.created_at,
                updated_at=ds.updated_at,
                documents_count=doc_count
            ))
        
        pages = (total + size - 1) // size
        
        return PaginatedResponse(
            items=ds_responses,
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
        logger.error(f"❌ Failed to list data sources: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve data sources"
        )


@router.get("/{data_source_id}", response_model=DataSourceResponse)
async def get_data_source(
    data_source_id: str = Path(..., description="Data source ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific data source."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get data source with knowledge base for ownership verification
        result = await db.execute(
            select(DataSource)
            .options(selectinload(DataSource.knowledge_base))
            .where(
                DataSource.id == data_source_id,
                DataSource.is_active == True
            )
        )
        ds = result.scalar_one_or_none()
        
        if not ds:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Data source not found"
            )
        
        # Verify ownership
        if ds.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Get document count
        doc_count_result = await db.execute(
            select(func.count(Document.id)).where(
                Document.data_source_id == data_source_id
            )
        )
        doc_count = doc_count_result.scalar()
        
        return DataSourceResponse(
            id=ds.id,
            name=ds.name,
            category=ds.category,
            description=ds.description,
            knowledge_base_id=ds.knowledge_base_id,
            is_active=ds.is_active,
            created_at=ds.created_at,
            updated_at=ds.updated_at,
            documents_count=doc_count
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get data source {data_source_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve data source"
        )


@router.put("/{data_source_id}", response_model=DataSourceResponse)
async def update_data_source(
    data_source_id: str,
    update_data: DataSourceUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Update a data source."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get data source with knowledge base for ownership verification
        result = await db.execute(
            select(DataSource)
            .options(selectinload(DataSource.knowledge_base))
            .where(
                DataSource.id == data_source_id,
                DataSource.is_active == True
            )
        )
        ds = result.scalar_one_or_none()
        
        if not ds:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Data source not found"
            )
        
        # Verify ownership
        if ds.knowledge_base.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Check for name conflicts if name is being updated
        if update_data.name and update_data.name != ds.name:
            existing = await db.execute(
                select(DataSource).where(
                    DataSource.knowledge_base_id == ds.knowledge_base_id,
                    DataSource.name == update_data.name,
                    DataSource.id != data_source_id,
                    DataSource.is_active == True
                )
            )
            if existing.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Data source with this name already exists in this knowledge base"
                )
        
        # Update fields
        update_dict = update_data.dict(exclude_unset=True)
        if update_dict:
            await db.execute(
                update(DataSource)
                .where(DataSource.id == data_source_id)
                .values(**update_dict)
            )
            await db.commit()
            await db.refresh(ds)
        
        logger.info(f"✅ Data source updated: {data_source_id}")
        
        # Get document count
        doc_count_result = await db.execute(
            select(func.count(Document.id)).where(
                Document.data_source_id == data_source_id
            )
        )
        doc_count = doc_count_result.scalar()
        
        return DataSourceResponse(
            id=ds.id,
            name=ds.name,
            category=ds.category,
            description=ds.description,
            knowledge_base_id=ds.knowledge_base_id,
            is_active=ds.is_active,
            created_at=ds.created_at,
            updated_at=ds.updated_at,
            documents_count=doc_count
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to update data source {data_source_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update data source"
        )
    
