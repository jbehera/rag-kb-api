"""
Chat service for handling conversations with knowledge base context using GPT.
"""

import json
import time
from typing import List, Dict, Any, Optional, AsyncGenerator
import httpx
import uuid
import openai
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from loguru import logger

from app.core.config import settings
from app.models.knowledge_base import ChatSession, ChatMessage, ChatSessionStatus, UserInteraction
from app.services.vector_store import vector_store_service
from app.utils.text_processing import text_processor


class ChatService:
    """
    Service for handling chat operations with knowledge base context.
    """
    
    def __init__(self):
        # Initialize OpenAI client
        openai.api_key = settings.OPENAI_API_KEY
        self.model = settings.OPENAI_MODEL
        self.max_context_tokens = 8000  # Reserve tokens for response
        self.max_response_tokens = 2000
    
    async def create_chat_session(
        self,
        name: str,
        knowledge_base_id: str,
        user_id: str,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Create a new chat session.
        
        Args:
            name: Session name
            knowledge_base_id: Knowledge base ID
            user_id: User ID
            db: Database session
            
        Returns:
            Dict[str, Any]: Created session information
        """
        try:
            import uuid
            
            session = ChatSession(
                id=str(uuid.uuid4()),
                name=name,
                knowledge_base_id=knowledge_base_id,
                user_id=user_id,
                status=ChatSessionStatus.ACTIVE
            )
            
            db.add(session)
            await db.commit()
            await db.refresh(session)
            
            # Log user interaction
            await self._log_user_interaction(
                user_id=user_id,
                action="create_chat_session",
                resource_type="chat_session",
                resource_id=session.id,
                db=db
            )
            
            logger.info(f"✅ Chat session created: {session.id}")
            
            # return {
            #     "session_id": session.id,
            #     "name": session.name,
            #     "knowledge_base_id": session.knowledge_base_id,
            #     "status": session.status,
            #     "created_at": session.created_at
            # }
            return {
                "id": session.id,
                "name": session.name,
                "knowledge_base_id": session.knowledge_base_id,
                "user_id": session.user_id,
                "status": session.status,
                "created_at": session.created_at,
                "updated_at": session.updated_at,
                "message_count": 0
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to create chat session: {e}")
            raise
    
    async def send_message(
        self,
        message: str,
        chat_session_id: str,
        user_id: str,
        db: AsyncSession,
        use_context: bool = True,
        top_k: int = 5
    ) -> AsyncGenerator[Any, None]:
        """
        Send a message and get AI response with knowledge base context.
        
        Args:
            message: User message
            chat_session_id: Chat session ID
            user_id: User ID
            use_context: Whether to use knowledge base context
            top_k: Number of context documents to retrieve
            db: Database session
            
        Returns:
            Dict[str, Any]: AI response with metadata
        """
        start_time = time.time()
        
        try:
            # Get chat session
            result = await db.execute(
                select(ChatSession).where(ChatSession.id == chat_session_id)
            )
            session = result.scalar_one_or_none()
            
            if not session:
                raise ValueError("Chat session not found")
            
            if session.user_id != user_id:
                raise ValueError("Access denied to chat session")
            
            context_documents = []
            context_text = ""
            
            # Retrieve context from knowledge base if requested
            if use_context:
                context_results = await vector_store_service.similarity_search(
                    knowledge_base_id=session.knowledge_base_id,
                    query=message,
                    top_k=top_k
                )
                
                context_documents = [
                    {
                        "content": result["content"][:500],  # Limit content length
                        "score": result["score"],
                        "document_id": result["metadata"].get("document_id"),
                        "filename": result["metadata"].get("filename"),
                        "category": result["metadata"].get("category")
                    }
                    for result in context_results
                ]
                
                # Build context text
                context_text = "\n\n".join([
                    f"Document: {doc['filename']}\nContent: {result['content']}"
                    for doc, result in zip(context_documents, context_results)
                ])
            
            # Get chat history for context
            chat_history = await self._get_recent_chat_history(chat_session_id, db, limit=5)
            
            # Generate AI response
            # ai_response = await self._generate_ai_response(
            #     user_message=message,
            #     context_text=context_text,
            #     chat_history=chat_history
            # ) 

            # Use Ollama for local inference
            ai_response = ""
            async for chunk in self._generate_ai_response_ollama_stream(
                user_message=message,
                context_text=context_text,
                chat_history=chat_history
            ):
                ai_response += chunk
                yield chunk

            # Calculate response time and token count
            response_time = time.time() - start_time
            token_count = text_processor.calculate_tokens(message + ai_response)
            
            # Save message to database
            chat_message = ChatMessage(
                id=str(uuid.uuid4()),
                chat_session_id=chat_session_id,
                user_message=message,
                assistant_response=ai_response,
                context_documents=[doc["document_id"] for doc in context_documents if doc["document_id"]],
                response_time=response_time,
                token_count=token_count
            )
            
            db.add(chat_message)
            await db.commit()
            await db.refresh(chat_message)
            
            # Log user interaction
            await self._log_user_interaction(
                user_id=user_id,
                action="send_message",
                resource_type="chat_message",
                resource_id=chat_message.id,
                metadata={
                    "message_length": len(message),
                    "response_length": len(ai_response),
                    "context_used": use_context,
                    "context_documents": len(context_documents)
                },
                db=db
            )
            
            logger.info(f"✅ Message processed in {response_time:.2f}s: {chat_session_id}")
            
            yield {
                "id": chat_message.id,
                "user_message": message,
                "assistant_response": ai_response,
                "context_documents": context_documents,
                "response_time": response_time,
                "token_count": token_count,
                "created_at": chat_message.created_at
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to process message: {e}")
            raise
    
    async def _generate_ai_response(
        self,
        user_message: str,
        context_text: str = "",
        chat_history: List[Dict] = None
    ) -> str:
        """
        Generate AI response using OpenAI GPT.
        
        Args:
            user_message: The user's message
            context_text: Context from knowledge base
            chat_history: Previous chat messages
            
        Returns:
            str: AI response
        """
        try:
            # Build system prompt
            system_prompt = """You are a helpful AI assistant with access to a knowledge base. 
When answering questions, use the provided context information when relevant, but also use your general knowledge when appropriate.
If the context doesn't contain relevant information, say so clearly and provide the best answer you can based on your training.
Be concise, accurate, and helpful."""
            
            # Build messages for OpenAI
            messages = [{"role": "system", "content": system_prompt}]
            
            # Add chat history for context
            if chat_history:
                for history_item in chat_history[-3:]:  # Last 3 exchanges
                    messages.append({"role": "user", "content": history_item["user_message"]})
                    messages.append({"role": "assistant", "content": history_item["assistant_response"]})
            
            # Add context if available
            if context_text:
                context_prompt = f"""Relevant information from the knowledge base:
{context_text}

Please answer the following question using the above context when relevant:"""
                messages.append({"role": "user", "content": context_prompt})
            
            # Add current user message
            messages.append({"role": "user", "content": user_message})
            
            # Ensure we don't exceed token limits
            total_tokens = sum(text_processor.calculate_tokens(msg["content"]) for msg in messages)
            if total_tokens > self.max_context_tokens:
                # Truncate context or history if needed
                messages = self._truncate_messages(messages, self.max_context_tokens)
            
            # Call OpenAI API
            response = await openai.ChatCompletion.acreate(
                model=self.model,
                messages=messages,
                max_tokens=self.max_response_tokens,
                temperature=0.7,
                top_p=1.0,
                frequency_penalty=0.0,
                presence_penalty=0.0
            )
            
            ai_response = response.choices[0].message.content.strip()
            
            if not ai_response:
                ai_response = "I apologize, but I couldn't generate a proper response. Please try rephrasing your question."
            
            return ai_response
            
        except Exception as e:
            logger.error(f"❌ AI response generation failed: {e}")
            return f"I apologize, but I encountered an error while processing your request. Please try again later."
    
    async def _generate_ai_response_ollama(
        self,
        user_message: str,
        context_text: str = "",
        chat_history: List[Dict] = None
    ) -> str:
        """
        Generate AI response using Ollama (local inference).
        
        Args:
            user_message: The user's message
            context_text: Context from knowledge base
            chat_history: Previous chat messages
            
        Returns:
            str: AI response
        """
        try:
            # Build system prompt
            system_prompt = """You are a helpful AI assistant with access to a knowledge base. 
When answering questions, use the provided context information when relevant, but also use your general knowledge when appropriate.
If the context doesn't contain relevant information, say so clearly and provide the best answer you can based on your training.
Be concise, accurate, and helpful."""
            
            # Build conversation string (Ollama doesn’t support role-based messages like OpenAI)
            conversation = [f"System: {system_prompt}"]

            if chat_history:
                for history_item in chat_history[-3:]:  # last 3 exchanges
                    conversation.append(f"User: {history_item['user_message']}")
                    conversation.append(f"Assistant: {history_item['assistant_response']}")

            if context_text:
                context_prompt = f"""Relevant information from the knowledge base:
{context_text}

Please answer the following question using the above context when relevant:"""
                conversation.append(f"User: {context_prompt}")

            conversation.append(f"User: {user_message}")
            full_prompt = "\n".join(conversation)

            # TODO: optional - implement token counting/truncation like OpenAI version
            # if exceeds self.max_context_tokens: truncate

            # Call Ollama locally
            async with httpx.AsyncClient(timeout=None) as client:
                response_text = ""
                async with client.stream(
                    "POST",
                    "http://localhost:11434/api/generate",
                    json={
                        "model": "llama3",
                        "prompt": full_prompt,
                        "stream": True,
                    },
                ) as response:
                    async for line in response.aiter_lines():
                        if line:
                            try:
                                data = json.loads(line)
                                if "response" in data:
                                    response_text += data["response"]
                                if data.get("done", False):
                                    break
                            except json.JSONDecodeError:
                                continue

            ai_response = response_text.strip()
            if not ai_response:
                ai_response = "I apologize, but I couldn't generate a proper response. Please try rephrasing your question."

            return ai_response

        except Exception as e:
            logger.error(f"❌ AI response generation failed: {e}")
            return "I apologize, but I encountered an error while processing your request. Please try again later."

    async def _generate_ai_response_ollama_stream(
        self,
        user_message: str,
        context_text: str = "",
        chat_history: List[Dict] = None
    ) -> AsyncGenerator[str, None]:
        """
        Generate AI response using Ollama (local inference).
        
        Args:
            user_message: The user's message
            context_text: Context from knowledge base
            chat_history: Previous chat messages
            
        Returns:
            AsyncGenerator[str, None]: AI response chunks
        """
        try:
            # Build system prompt
            system_prompt = """You are a helpful AI assistant with access to a knowledge base. 
When answering questions, use the provided context information when relevant, but also use your general knowledge when appropriate.
If the context doesn't contain relevant information, say so clearly and provide the best answer you can based on your training.
Be concise, accurate, and helpful."""
            
            # Build conversation string (Ollama doesn’t support role-based messages like OpenAI)
            conversation = [f"System: {system_prompt}"]

            if chat_history:
                for history_item in chat_history[-3:]:  # last 3 exchanges
                    conversation.append(f"User: {history_item['user_message']}")
                    conversation.append(f"Assistant: {history_item['assistant_response']}")

            if context_text:
                context_prompt = f"""Relevant information from the knowledge base:
{context_text}

Please answer the following question using the above context when relevant:"""
                conversation.append(f"User: {context_prompt}")

            conversation.append(f"User: {user_message}")
            full_prompt = "\n".join(conversation)

            # TODO: optional - implement token counting/truncation like OpenAI version
            # if exceeds self.max_context_tokens: truncate

            # Call Ollama locally
            async with httpx.AsyncClient(timeout=None) as client:
                response_text = ""
                async with client.stream(
                    "POST",
                    "http://localhost:11434/api/generate",
                    json={"model": "llama3", "prompt": full_prompt, "stream": True},
                ) as response:
                    async for line in response.aiter_lines():
                        if line:
                            try:
                                data = json.loads(line)
                                if "response" in data:
                                    chunk = data["response"]
                                    response_text += chunk
                                    yield chunk   # 🚀 yield as soon as we get it
                                if data.get("done", False):
                                    break
                            except json.JSONDecodeError:
                                continue

            # ai_response = response_text.strip()
            # if not ai_response:
            #     ai_response = "I apologize, but I couldn't generate a proper response. Please try rephrasing your question."

            # return ai_response

        except Exception as e:
            logger.error(f"❌ AI response generation failed: {e}")
            yield "I apologize, but I encountered an error while processing your request. Please try again later."



    def _truncate_messages(self, messages: List[Dict], max_tokens: int) -> List[Dict]:
        """Truncate messages to fit within token limit."""
        # Keep system message and current user message
        system_msg = messages[0]
        current_msg = messages[-1]
        
        # Calculate tokens for essential messages
        essential_tokens = (
            text_processor.calculate_tokens(system_msg["content"]) +
            text_processor.calculate_tokens(current_msg["content"])
        )
        
        # Available tokens for history and context
        available_tokens = max_tokens - essential_tokens - 100  # Buffer
        
        # Build truncated messages
        truncated = [system_msg]
        current_tokens = essential_tokens
        
        # Add messages from most recent backwards
        for msg in reversed(messages[1:-1]):
            msg_tokens = text_processor.calculate_tokens(msg["content"])
            if current_tokens + msg_tokens <= available_tokens:
                truncated.insert(-1, msg)
                current_tokens += msg_tokens
            else:
                break
        
        truncated.append(current_msg)
        return truncated
    
    async def _get_recent_chat_history(
        self,
        chat_session_id: str,
        db: AsyncSession,
        limit: int = 5
    ) -> List[Dict]:
        """Get recent chat history for context."""
        try:
            result = await db.execute(
                select(ChatMessage)
                .where(ChatMessage.chat_session_id == chat_session_id)
                .order_by(ChatMessage.created_at.desc())
                .limit(limit)
            )
            messages = result.scalars().all()
            
            return [
                {
                    "user_message": msg.user_message,
                    "assistant_response": msg.assistant_response,
                    "created_at": msg.created_at
                }
                for msg in reversed(messages)  # Reverse to get chronological order
            ]
            
        except Exception as e:
            logger.error(f"❌ Failed to get chat history: {e}")
            return []
    
    async def get_chat_history(
        self,
        chat_session_id: str,
        user_id: str,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 50
    ) -> Dict[str, Any]:
        """
        Get chat history for a session.
        
        Args:
            chat_session_id: Chat session ID
            user_id: User ID
            page: Page number
            page_size: Messages per page
            db: Database session
            
        Returns:
            Dict[str, Any]: Chat history with pagination
        """
        try:
            # Verify session access
            session_result = await db.execute(
                select(ChatSession).where(
                    ChatSession.id == chat_session_id,
                    ChatSession.user_id == user_id
                )
            )
            session = session_result.scalar_one_or_none()
            
            if not session:
                raise ValueError("Chat session not found or access denied")
            
            # Get total count
            count_result = await db.execute(
                select(ChatMessage).where(ChatMessage.chat_session_id == chat_session_id)
            )
            total_count = len(count_result.scalars().all())
            
            # Get messages with pagination
            offset = (page - 1) * page_size
            result = await db.execute(
                select(ChatMessage)
                .where(ChatMessage.chat_session_id == chat_session_id)
                .order_by(ChatMessage.created_at.asc())
                .offset(offset)
                .limit(page_size)
            )
            messages = result.scalars().all()
            
            return {
                "chat_session_id": chat_session_id,
                "messages": [
                    {
                        "id": msg.id,
                        "user_message": msg.user_message,
                        "assistant_response": msg.assistant_response,
                        "context_documents": msg.context_documents,
                        "response_time": msg.response_time,
                        "created_at": msg.created_at
                    }
                    for msg in messages
                ],
                "total_count": total_count,
                "page": page,
                "page_size": page_size,
                "total_pages": (total_count + page_size - 1) // page_size
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get chat history: {e}")
            raise
    
    async def delete_chat_session(
        self,
        chat_session_id: str,
        user_id: str,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Delete a chat session and all its messages.
        
        Args:
            chat_session_id: Chat session ID
            user_id: User ID
            db: Database session
            
        Returns:
            Dict[str, Any]: Deletion result
        """
        try:
            # Verify session access
            session_result = await db.execute(
                select(ChatSession).where(
                    ChatSession.id == chat_session_id,
                    ChatSession.user_id == user_id
                )
            )
            session = session_result.scalar_one_or_none()
            
            if not session:
                raise ValueError("Chat session not found or access denied")
            
            # Delete all messages in the session
            await db.execute(
                delete(ChatMessage).where(ChatMessage.chat_session_id == chat_session_id)
            )
            
            # Delete the session
            await db.execute(
                delete(ChatSession).where(ChatSession.id == chat_session_id)
            )
            
            await db.commit()
            
            # Log user interaction
            await self._log_user_interaction(
                user_id=user_id,
                action="delete_chat_session",
                resource_type="chat_session",
                resource_id=chat_session_id,
                db=db
            )
            
            logger.info(f"✅ Chat session deleted: {chat_session_id}")
            
            return {
                "session_id": chat_session_id,
                "status": "deleted",
                "message": "Chat session deleted successfully"
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to delete chat session: {e}")
            raise
    
    async def _log_user_interaction(
        self,
        user_id: str,
        action: str,
        db: AsyncSession,
        resource_type: str,
        resource_id: str,
        metadata: Optional[Dict] = None
    ):
        """Log user interaction for analytics."""
        try:
            import uuid
            
            interaction = UserInteraction(
                id=str(uuid.uuid4()),
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                metadata=metadata
            )
            
            db.add(interaction)
            await db.commit()
            
        except Exception as e:
            logger.error(f"❌ Failed to log user interaction: {e}")


# Global chat service instance
chat_service = ChatService()