"""
SQLAlchemy models for the knowledge base application.
"""

import uuid
from datetime import datetime
from typing import List, Optional
from sqlalchemy import (
    Column, String, Text, DateTime, Integer, Boolean, 
    ForeignKey, JSON, Float, Enum as SQLEnum, UniqueConstraint
)
from sqlalchemy.dialects.mysql import CHAR, LONGTEXT
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.sql import func
import enum

from app.db.database import Base


class DocumentStatus(str, enum.Enum):
    """Document processing status."""
    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class ChatSessionStatus(str, enum.Enum):
    """Chat session status."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class KnowledgeBase(Base):
    """Knowledge base model."""
    
    __tablename__ = "knowledge_bases"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
    
    # Relationships
    data_sources: Mapped[List["DataSource"]] = relationship(
        "DataSource", back_populates="knowledge_base", cascade="all, delete-orphan"
    )
    chat_sessions: Mapped[List["ChatSession"]] = relationship(
        "ChatSession", back_populates="knowledge_base", cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<KnowledgeBase(id={self.id}, name={self.name})>"


class DataSource(Base):
    """Data source model for organizing documents by category."""
    
    __tablename__ = "data_sources"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    knowledge_base_id: Mapped[str] = mapped_column(CHAR(36), ForeignKey("knowledge_bases.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    # Relationships
    knowledge_base: Mapped["KnowledgeBase"] = relationship("KnowledgeBase", back_populates="data_sources")
    documents: Mapped[List["Document"]] = relationship(
        "Document", back_populates="data_source", cascade="all, delete-orphan"
    )
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('knowledge_base_id', 'name', name='uq_datasource_kb_name'),
    )
    
    def __repr__(self):
        return f"<DataSource(id={self.id}, name={self.name}, category={self.category})>"


class Document(Base):
    """Document model."""
    
    __tablename__ = "documents"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)  # in bytes
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256 hash
    data_source_id: Mapped[str] = mapped_column(CHAR(36), ForeignKey("data_sources.id"), nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(SQLEnum(DocumentStatus), default=DocumentStatus.PENDING)
    processing_error: Mapped[Optional[str]] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    vector_store_id: Mapped[Optional[str]] = mapped_column(String(255))  # ChromaDB collection ID
    doc_meta: Mapped[Optional[dict]] = mapped_column(JSON)
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    # Relationships
    data_source: Mapped["DataSource"] = relationship("DataSource", back_populates="documents")
    
    def __repr__(self):
        return f"<Document(id={self.id}, filename={self.filename}, status={self.status})>"


class ChatSession(Base):
    """Chat session model."""
    
    __tablename__ = "chat_sessions"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    knowledge_base_id: Mapped[str] = mapped_column(CHAR(36), ForeignKey("knowledge_bases.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status: Mapped[ChatSessionStatus] = mapped_column(SQLEnum(ChatSessionStatus), default=ChatSessionStatus.ACTIVE)
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    # Relationships
    knowledge_base: Mapped["KnowledgeBase"] = relationship("KnowledgeBase", back_populates="chat_sessions")
    messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage", back_populates="chat_session", cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<ChatSession(id={self.id}, name={self.name}, status={self.status})>"


class ChatMessage(Base):
    """Chat message model."""
    
    __tablename__ = "chat_messages"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    chat_session_id: Mapped[str] = mapped_column(CHAR(36), ForeignKey("chat_sessions.id"), nullable=False)
    user_message: Mapped[str] = mapped_column(LONGTEXT, nullable=False)
    assistant_response: Mapped[str] = mapped_column(LONGTEXT, nullable=False)
    context_documents: Mapped[Optional[List]] = mapped_column(JSON)  # List of document IDs used for context
    response_time: Mapped[Optional[float]] = mapped_column(Float)  # Response time in seconds
    token_count: Mapped[Optional[int]] = mapped_column(Integer)
    feedback_score: Mapped[Optional[int]] = mapped_column(Integer)  # 1-5 rating
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    # Relationships
    chat_session: Mapped["ChatSession"] = relationship("ChatSession", back_populates="messages")
    
    def __repr__(self):
        return f"<ChatMessage(id={self.id}, chat_session_id={self.chat_session_id})>"


class UserInteraction(Base):
    """User interaction tracking model."""
    
    __tablename__ = "user_interactions"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)  # create_kb, upload_doc, chat, etc.
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)  # knowledge_base, document, chat
    resource_id: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_metadata: Mapped[Optional[dict]] = mapped_column(JSON)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))  # IPv6 compatible
    user_agent: Mapped[Optional[str]] = mapped_column(Text)
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    def __repr__(self):
        return f"<UserInteraction(id={self.id}, user_id={self.user_id}, action={self.action})>"


class DocumentChunk(Base):
    """Document chunk model for vector storage tracking."""
    
    __tablename__ = "document_chunks"
    
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id: Mapped[str] = mapped_column(CHAR(36), ForeignKey("documents.id"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(LONGTEXT, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_id: Mapped[Optional[str]] = mapped_column(String(255))  # ID in vector store
    doc_metadata: Mapped[Optional[dict]] = mapped_column(JSON)
    # created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('document_id', 'chunk_index', name='uq_document_chunk_index'),
    )
    
    def __repr__(self):
        return f"<DocumentChunk(id={self.id}, document_id={self.document_id}, chunk_index={self.chunk_index})>"