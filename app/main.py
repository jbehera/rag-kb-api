"""
Knowledge Base FastAPI Application
Main entry point for the application.
"""

import os
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.database import init_db
from app.middleware.auth import AuthMiddleware
from app.api.v1.router import api_router
from app.services.vector_store import vector_store_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("🚀 Starting Knowledge Base API...")
    
    # Initialize database
    await init_db()
    logger.info("✅ Database initialized")
    
    # Initialize vector store
    await vector_store_service.initialize()
    logger.info("✅ Vector store initialized")
    
    yield
    
    # Shutdown
    logger.info("🛑 Shutting down Knowledge Base API...")
    await vector_store_service.cleanup()
    logger.info("✅ Cleanup completed")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    
    # Setup logging
    setup_logging()
    
    # Create FastAPI app
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Production-grade Knowledge Base API with vector search capabilities",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=lifespan
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.DEBUG else settings.ALLOWED_HOSTS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Add custom auth middleware
    app.add_middleware(AuthMiddleware)
    
    # Exception handlers
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.exception(f"Global exception handler caught: {exc}")
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "detail": str(exc) if settings.DEBUG else "An unexpected error occurred"
            }
        )
    
    # Health check endpoint
    @app.get("/health")
    async def health_check():
        return {
            "status": "healthy",
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION
        }
    
    # Include API routes
    app.include_router(api_router, prefix="/api/v1")
    
    # Mount static files if needed
    if os.path.exists("static"):
        app.mount("/static", StaticFiles(directory="static"), name="static")
    
    logger.info(f"✅ FastAPI app created - {settings.APP_NAME} v{settings.APP_VERSION}")
    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower()
    )