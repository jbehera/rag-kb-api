"""
Search API endpoints for knowledge base vector search and chat functionality.
"""

import time
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from loguru import logger

from app.db.database import get_db
from app.middleware.auth import auth_service
from app.models.knowledge_base import KnowledgeBase, DataSource, Document, ChatSession, ChatMessage
from app.schemas.knowledge_base import (
    SearchRequest, SearchResponse, SearchResult,
    ChatMessageRequest, ChatMessageResponse, ChatSessionCreate, ChatSessionResponse,
    ChatHistoryResponse, PaginatedResponse, ErrorResponse
)
from app.services.vector_store import vector_store_service
from app.services.chat_service import ChatService


router = APIRouter(prefix="/search", tags=["Search & Chat"])
chat_service = ChatService()


@router.post("/", response_model=SearchResponse)
async def search_knowledge_base(
    search_request: SearchRequest,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Perform vector similarity search in a knowledge base."""
    try:
        start_time = time.time()
        user_id = auth_service.get_current_user(request)
        
        # Verify knowledge base ownership
        kb_result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == search_request.knowledge_base_id,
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
        
        # Prepare search filters
        filter_metadata = {}
        if search_request.filter_categories:
            # Get data sources in the specified categories
            ds_result = await db.execute(
                select(DataSource.id).where(
                    DataSource.knowledge_base_id == search_request.knowledge_base_id,
                    DataSource.category.in_(search_request.filter_categories),
                    DataSource.is_active == True
                )
            )
            data_source_ids = [row[0] for row in ds_result.fetchall()]
            
            if not data_source_ids:
                return SearchResponse(
                    results=[],
                    total_count=0,
                    query=search_request.query,
                    response_time=time.time() - start_time
                )
        
        # Perform vector search
        search_results = await vector_store_service.similarity_search(
            knowledge_base_id=search_request.knowledge_base_id,
            query=search_request.query,
            top_k=search_request.top_k,
            filter_metadata=filter_metadata if search_request.filter_categories else None
        )
        
        # Enrich results with document information
        enriched_results = []
        for result in search_results:
            document_id = result["metadata"].get("document_id")
            
            if document_id:
                # Get document and data source info
                doc_result = await db.execute(
                    select(Document, DataSource.category, DataSource.name.label('data_source_name'))
                    .join(DataSource, Document.data_source_id == DataSource.id)
                    .where(Document.id == document_id)
                )
                doc_info = doc_result.first()
                
                if doc_info:
                    document, category, data_source_name = doc_info
                    
                    search_result = SearchResult(
                        content=result["content"],
                        score=result["score"],
                        document_id=document_id,
                        document_name=document.original_filename,
                        data_source_category=category,
                        metadata={
                            **result["metadata"],
                            "data_source_name": data_source_name,
                            "file_type": document.file_type,
                            "file_size": document.file_size
                        }
                    )
                    enriched_results.append(search_result)
        
        response_time = time.time() - start_time
        
        logger.info(f"✅ Search completed: {len(enriched_results)} results in {response_time:.2f}s")
        
        return SearchResponse(
            results=enriched_results,
            total_count=len(enriched_results),
            query=search_request.query,
            response_time=response_time
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Search failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Search operation failed"
        )


@router.post("/chat/sessions", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_chat_session(
    session_data: ChatSessionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Create a new chat session for a knowledge base."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify knowledge base ownership
        kb_result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == session_data.knowledge_base_id,
                KnowledgeBase.user_id == user_id,
                KnowledgeBase.is_active == True
            )
        )
        if not kb_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        # Create chat session
        result = await chat_service.create_chat_session(
            name=session_data.name,
            knowledge_base_id=session_data.knowledge_base_id,
            user_id=user_id,
            db=db
        )
        
        return ChatSessionResponse(
            id=result["chat_session_id"],
            name=result["name"],
            knowledge_base_id=result["knowledge_base_id"],
            user_id=user_id,
            status=result["status"],
            created_at=result["created_at"],
            updated_at=result["created_at"],
            message_count=0
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to create chat session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create chat session"
        )


@router.post("/chat/message", response_model=ChatMessageResponse)
async def send_chat_message(
    message_request: ChatMessageRequest,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Send a message to a chat session and get AI response."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify chat session ownership
        session_result = await db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.knowledge_base))
            .where(
                ChatSession.id == message_request.chat_session_id,
                ChatSession.user_id == user_id
            )
        )
        chat_session = session_result.scalar_one_or_none()
        
        if not chat_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found"
            )
        
        # Send message and get response
        result = await chat_service.send_message(
            message=message_request.message,
            chat_session_id=message_request.chat_session_id,
            use_context=message_request.use_context,
            top_k=message_request.top_k,
            db=db
        )
        
        return ChatMessageResponse(
            id=result["id"],
            user_message=result["user_message"],
            assistant_response=result["assistant_response"],
            context_documents=result["context_documents"],
            response_time=result["response_time"],
            created_at=result["created_at"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to send chat message: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process chat message"
        )


@router.get("/chat/sessions", response_model=PaginatedResponse)
async def list_chat_sessions(
    request: Request,
    knowledge_base_id: Optional[str] = Query(None, description="Filter by knowledge base"),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Items per page"),
    db: AsyncSession = Depends(get_db)
):
    """List user's chat sessions."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Build query
        query = select(ChatSession).where(ChatSession.user_id == user_id)
        
        if knowledge_base_id:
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
            
            query = query.where(ChatSession.knowledge_base_id == knowledge_base_id)
        
        # Get total count
        count_query = select(func.count(ChatSession.id)).where(ChatSession.user_id == user_id)
        if knowledge_base_id:
            count_query = count_query.where(ChatSession.knowledge_base_id == knowledge_base_id)
        
        total_result = await db.execute(count_query)
        total = total_result.scalar()
        
        # Get paginated results
        offset = (page - 1) * size
        query = query.offset(offset).limit(size).order_by(ChatSession.updated_at.desc())
        
        result = await db.execute(query)
        chat_sessions = result.scalars().all()
        
        # Get message counts for each session
        session_responses = []
        for session in chat_sessions:
            msg_count_result = await db.execute(
                select(func.count(ChatMessage.id)).where(
                    ChatMessage.chat_session_id == session.id
                )
            )
            msg_count = msg_count_result.scalar()
            
            session_responses.append(ChatSessionResponse(
                id=session.id,
                name=session.name,
                knowledge_base_id=session.knowledge_base_id,
                user_id=session.user_id,
                status=session.status,
                created_at=session.created_at,
                updated_at=session.updated_at,
                message_count=msg_count
            ))
        
        pages = (total + size - 1) // size
        
        return PaginatedResponse(
            items=session_responses,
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
        logger.error(f"❌ Failed to list chat sessions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve chat sessions"
        )


@router.get("/chat/sessions/{session_id}", response_model=ChatSessionResponse)
async def get_chat_session(
    session_id: str = Path(..., description="Chat session ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific chat session."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Get chat session
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
        )
        chat_session = result.scalar_one_or_none()
        
        if not chat_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found"
            )
        
        # Get message count
        msg_count_result = await db.execute(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.chat_session_id == session_id
            )
        )
        msg_count = msg_count_result.scalar()
        
        return ChatSessionResponse(
            id=chat_session.id,
            name=chat_session.name,
            knowledge_base_id=chat_session.knowledge_base_id,
            user_id=chat_session.user_id,
            status=chat_session.status,
            created_at=chat_session.created_at,
            updated_at=chat_session.updated_at,
            message_count=msg_count
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get chat session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve chat session"
        )


@router.get("/chat/sessions/{session_id}/history", response_model=ChatHistoryResponse)
async def get_chat_history(
    session_id: str = Path(..., description="Chat session ID"),
    request: Request = None,
    limit: int = Query(50, ge=1, le=200, description="Number of messages to retrieve"),
    offset: int = Query(0, ge=0, description="Number of messages to skip"),
    db: AsyncSession = Depends(get_db)
):
    """Get chat history for a session."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify session ownership
        session_result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
        )
        if not session_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found"
            )
        
        # Get chat history
        history = await chat_service.get_chat_history(
            chat_session_id=session_id,
            db=db,
            limit=limit,
            offset=offset
        )
        
        # Convert to response format
        message_responses = [
            ChatMessageResponse(
                id=msg["id"],
                user_message=msg["user_message"],
                assistant_response=msg["assistant_response"],
                context_documents=msg["context_documents"],
                response_time=msg["response_time"],
                created_at=msg["created_at"]
            )
            for msg in history["messages"]
        ]
        
        return ChatHistoryResponse(
            chat_session_id=session_id,
            messages=message_responses,
            total_count=history["total_count"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get chat history: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve chat history"
        )


@router.delete("/chat/sessions/{session_id}/history", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_history(
    session_id: str = Path(..., description="Chat session ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Delete chat history for a session."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify session ownership
        session_result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
        )
        if not session_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found"
            )
        
        # Delete chat history
        await chat_service.delete_chat_history(
            chat_session_id=session_id,
            user_id=user_id,
            db=db
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to delete chat history: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete chat history"
        )


@router.delete("/chat/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_session(
    session_id: str = Path(..., description="Chat session ID"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Delete a chat session and its history."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify session ownership
        session_result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
        )
        chat_session = session_result.scalar_one_or_none()
        
        if not chat_session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found"
            )
        
        # Delete all messages in the session
        await db.execute(
            select(ChatMessage).where(ChatMessage.chat_session_id == session_id)
        )
        
        # Delete the session
        await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        
        await db.commit()
        
        logger.info(f"✅ Chat session deleted: {session_id}")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to delete chat session: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete chat session"
        )


@router.get("/suggestions")
async def get_search_suggestions(
    query: str = Query(..., min_length=2, description="Search query for suggestions"),
    knowledge_base_id: str = Query(..., description="Knowledge base ID"),
    limit: int = Query(5, ge=1, le=20, description="Number of suggestions"),
    request: Request = None,
    db: AsyncSession = Depends(get_db)
):
    """Get search suggestions based on document content."""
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
        
        # Perform a quick search to get suggestions
        search_results = await vector_store_service.similarity_search(
            knowledge_base_id=knowledge_base_id,
            query=query,
            top_k=limit * 2  # Get more results to provide variety
        )
        
        # Extract unique keywords/phrases from search results
        suggestions = []
        seen_content = set()
        
        for result in search_results:
            content = result["content"]
            
            # Extract meaningful phrases (simple implementation)
            words = content.lower().split()
            query_words = query.lower().split()
            
            # Find phrases that contain query words
            for i, word in enumerate(words):
                if any(q_word in word for q_word in query_words):
                    # Extract a phrase around the matching word
                    start = max(0, i - 2)
                    end = min(len(words), i + 3)
                    phrase = " ".join(words[start:end])
                    
                    if phrase not in seen_content and len(phrase) > len(query):
                        suggestions.append(phrase.title())
                        seen_content.add(phrase)
                        
                        if len(suggestions) >= limit:
                            break
            
            if len(suggestions) >= limit:
                break
        
        return {
            "query": query,
            "suggestions": suggestions[:limit]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get search suggestions: {e}")
        return {
            "query": query,
            "suggestions": []
        }