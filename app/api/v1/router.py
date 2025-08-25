"""
Main API router that includes all endpoint routers.
"""

from fastapi import APIRouter
from app.api.v1.endpoints import (
    knowledge_bases,
    data_sources,
    documents,
    chat,
    search,
    health
)

# Create main API router
api_router = APIRouter()

# Include all endpoint routers
api_router.include_router(
    health.router,
    prefix="/health",
    tags=["Health"]
)

api_router.include_router(
    knowledge_bases.router,
    prefix="/knowledge-bases",
    tags=["Knowledge Bases"]
)

api_router.include_router(
    data_sources.router,
    prefix="/data-sources",
    tags=["Data Sources"]
)

api_router.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documents"]
)

api_router.include_router(
    chat.router,
    prefix="/chat",
    tags=["Chat"]
)

api_router.include_router(
    search.router,
    prefix="/search",
    tags=["Search"]
)