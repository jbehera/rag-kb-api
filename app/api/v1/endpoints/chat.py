"""
Chat API endpoints.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from loguru import logger

from app.db.database import get_db
from app.middleware.auth import auth_service
from app.models.knowledge_base import ChatSession, KnowledgeBase
from app.schemas.knowledge_base import (
    ChatSessionCreate,
    ChatSessionResponse,
    ChatMessageRequest,
    ChatMessageResponse,
    ChatHistoryResponse,
    ErrorResponse
)
from app.services.chat_service import chat_service

router = APIRouter()


@router.post("/sessions", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_chat_session(
    request: Request,
    session_data: ChatSessionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new chat session."""
    try:
        user_id = auth_service.get_current_user(request)
        
        # Verify knowledge base exists and user has access
        kb_result = await db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.id == session_data.knowledge_base_id,
                KnowledgeBase.user_id == user_id
            )
        )
        
        if not kb_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )
        
        result = await chat_service.create_chat_session(
            name=session_data.name,
            knowledge_base_id=session_data.knowledge_base_id,
            user_id=user_id,
            db=db
        )
        
        return ChatSessionResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to create chat session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create chat session"
        )


@router.get("/sessions", response_model=List[ChatSessionResponse])
async def list_chat_sessions(
    request: Request,
    knowledge_base_id: str = Query(..., description="Knowledge base ID"),
    db: AsyncSession = Depends(get_db)
):
    """List user's chat sessions for a knowledge base."""
    try:
        user_id = auth_service.get_current_user(request)
        
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.knowledge_base_id == knowledge_base_id,
                ChatSession.user_id == user_id
            ).order_by(ChatSession.created_at.desc())
        )
        
        sessions = result.scalars().all()
        return [ChatSessionResponse.model_validate(session) for session in sessions]
        
    except Exception as e:
        logger.error(f"❌ Failed to list chat sessions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve chat sessions"
        )


# @router.post("/message", response_model=ChatMessageResponse)
# async def send_chat_message(
#     request: Request,
#     message_data: ChatMessageRequest,
#     db: AsyncSession = Depends(get_db)
# ):
#     """Send a message and get AI response."""
#     try:
#         user_id = auth_service.get_current_user(request)
        
#         result = await chat_service.send_message(
#             message=message_data.message,
#             chat_session_id=message_data.chat_session_id,
#             user_id=user_id,
#             use_context=message_data.use_context,
#             top_k=message_data.top_k or 5,
#             db=db
#         )
#         logger.debug(f"🚀 Response to client: {result}")
#         return ChatMessageResponse(result)
        
#     except Exception as e:
#         logger.error(f"❌ Failed to process chat message: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Failed to process message"
#         )


@router.post("/message/stream")
async def send_chat_message_stream(
    request: Request,
    message_data: ChatMessageRequest,
    db: AsyncSession = Depends(get_db)
):
    try:
        user_id = auth_service.get_current_user(request)

        async def event_generator():
            async for chunk in chat_service.send_message(
                message=message_data.message,
                chat_session_id=message_data.chat_session_id,
                user_id=user_id,
                use_context=message_data.use_context,
                top_k=message_data.top_k or 5,
                db=db
            ):
                # Convert chunk to string if it's a dict
                if isinstance(chunk, dict):
                    import json
                    chunk_text = json.dumps(chunk)
                else:
                    chunk_text = str(chunk)

                # Ensure proper SSE format and flush immediately
                yield f"data: {chunk_text}\n\n"


        return StreamingResponse(event_generator(), media_type="text/event-stream")
    
    except Exception as e:
        logger.error(f"❌ Failed to process chat message: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process message"
        )


@router.get("/history/{session_id}", response_model=ChatHistoryResponse)
async def get_chat_history(
    session_id: str,
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Messages per page"),
    db: AsyncSession = Depends(get_db)
):
    """Get chat history for a session."""
    try:
        user_id = auth_service.get_current_user(request)
        
        result = await chat_service.get_chat_history(
            chat_session_id=session_id,
            user_id=user_id,
            page=page,
            page_size=page_size,
            db=db
        )
        
        return ChatHistoryResponse(**result)
        
    except Exception as e:
        logger.error(f"❌ Failed to get chat history: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve chat history"
        )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_session(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Delete a chat session and all its messages."""
    try:
        user_id = auth_service.get_current_user(request)
        
        await chat_service.delete_chat_session(
            chat_session_id=session_id,
            user_id=user_id,
            db=db
        )
        
    except Exception as e:
        logger.error(f"❌ Failed to delete chat session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete chat session"
        )