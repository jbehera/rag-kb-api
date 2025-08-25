"""
Pydantic schemas for request/response validation.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class DocumentStatusEnum(str, Enum):
    """Document processing status."""
    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class ChatSessionStatusEnum(str, Enum):
    """Chat session status."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


# Knowledge Base Schemas
class KnowledgeBaseCreate(BaseModel):
    """Schema for creating a knowledge base."""
    name: str = Field(..., min_length=1, max_length=255, description="Knowledge base name")
    description: Optional[str] = Field(None, description="Knowledge base description")


class KnowledgeBaseUpdate(BaseModel):
    """Schema for updating a knowledge base."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class KnowledgeBaseResponse(BaseModel):
    """Schema for knowledge base response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    name: str
    description: Optional[str]
    user_id: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    data_sources_count: Optional[int] = None
    documents_count: Optional[int] = None


# Data Source Schemas
class DataSourceCreate(BaseModel):
    """Schema for creating a data source."""
    knowledge_base_id: str = Field(..., description="Knowledge base ID")
    name: str = Field(..., min_length=1, max_length=255, description="Data source name")
    category: str = Field(..., min_length=1, max_length=100, description="Category (math, science, history, etc.)")
    description: Optional[str] = Field(None, description="Data source description")


class DataSourceUpdate(BaseModel):
    """Schema for updating a data source."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    category: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class DataSourceResponse(BaseModel):
    """Schema for data source response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    name: str
    category: str
    description: Optional[str]
    knowledge_base_id: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    documents_count: Optional[int] = None


# Document Schemas
class DocumentResponse(BaseModel):
    """Schema for document response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    data_source_id: str
    status: DocumentStatusEnum
    processing_error: Optional[str]
    chunk_count: int
    metadata: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    """Schema for document upload response."""
    id: str
    filename: str
    file_size: int
    status: str
    message: str


class DocumentSyncRequest(BaseModel):
    """Schema for document sync request."""
    document_ids: List[str] = Field(..., description="List of document IDs to sync")
    knowledge_base_id: str = Field(..., description="Knowledge base ID")


class DocumentSyncResponse(BaseModel):
    """Schema for document sync response."""
    success_count: int
    failed_count: int
    results: List[Dict[str, Any]]
    message: str


# Chat Schemas
class ChatSessionCreate(BaseModel):
    """Schema for creating a chat session."""
    name: str = Field(..., min_length=1, max_length=255, description="Chat session name")
    knowledge_base_id: str = Field(..., description="Knowledge base ID")


class ChatSessionResponse(BaseModel):
    """Schema for chat session response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    name: str
    knowledge_base_id: str
    user_id: str
    status: ChatSessionStatusEnum
    created_at: datetime
    updated_at: datetime
    message_count: Optional[int] = None


class ChatMessageRequest(BaseModel):
    """Schema for chat message request."""
    message: str = Field(..., min_length=1, description="User message")
    chat_session_id: str = Field(..., description="Chat session ID")
    use_context: bool = Field(True, description="Whether to use knowledge base context")
    top_k: Optional[int] = Field(5, ge=1, le=20, description="Number of context documents to retrieve")


class ChatMessageResponse(BaseModel):
    """Schema for chat message response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    user_message: str
    assistant_response: str
    context_documents: Optional[List[Dict[str, Any]]]
    response_time: Optional[float]
    created_at: datetime


class ChatHistoryResponse(BaseModel):
    """Schema for chat history response."""
    chat_session_id: str
    messages: List[ChatMessageResponse]
    total_count: int


# Search Schemas
class SearchRequest(BaseModel):
    """Schema for vector search request."""
    query: str = Field(..., min_length=1, description="Search query")
    knowledge_base_id: str = Field(..., description="Knowledge base ID")
    top_k: Optional[int] = Field(5, ge=1, le=20, description="Number of results to return")
    filter_categories: Optional[List[str]] = Field(None, description="Filter by data source categories")


class SearchResult(BaseModel):
    """Schema for search result."""
    content: str
    score: float
    document_id: str
    document_name: str
    data_source_category: str
    metadata: Optional[Dict[str, Any]]


class SearchResponse(BaseModel):
    """Schema for search response."""
    results: List[SearchResult]
    total_count: int
    query: str
    response_time: float


# Statistics Schemas
class KnowledgeBaseStats(BaseModel):
    """Schema for knowledge base statistics."""
    knowledge_base_id: str
    total_documents: int
    total_chunks: int
    categories: Dict[str, int]
    file_types: Dict[str, int]
    processing_status: Dict[str, int]
    storage_size: int  # in bytes
    last_updated: Optional[datetime]


class UserStats(BaseModel):
    """Schema for user statistics."""
    user_id: str
    total_knowledge_bases: int
    total_documents: int
    total_chat_sessions: int
    total_messages: int
    storage_usage: int  # in bytes


# Error Schemas
class ErrorResponse(BaseModel):
    """Schema for error responses."""
    error: str
    detail: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ValidationError(BaseModel):
    """Schema for validation errors."""
    field: str
    message: str


class ValidationErrorResponse(BaseModel):
    """Schema for validation error responses."""
    error: str = "Validation Error"
    details: List[ValidationError]
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# Pagination Schemas
class PaginationParams(BaseModel):
    """Schema for pagination parameters."""
    page: int = Field(1, ge=1, description="Page number")
    size: int = Field(20, ge=1, le=100, description="Items per page")


class PaginatedResponse(BaseModel):
    """Schema for paginated responses."""
    items: List[Any]
    total: int
    page: int
    size: int
    pages: int
    has_next: bool
    has_prev: bool


# Health Check Schema
class HealthCheckResponse(BaseModel):
    """Schema for health check response."""
    status: str
    app_name: str
    version: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    database_status: str
    vector_store_status: str
    dependencies: Dict[str, str]