"""
Application configuration management using Pydantic settings.
"""

import os
from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path


class Settings(BaseSettings):
    """Application settings."""
    
    # Application
    APP_NAME: str = Field(default="Knowledge Base API", env="APP_NAME")
    APP_VERSION: str = Field(default="1.0.0", env="APP_VERSION")
    DEBUG: bool = Field(default=True, env="DEBUG")
    HOST: str = Field(default="0.0.0.0", env="HOST")
    PORT: int = Field(default=8000, env="PORT")
    SECRET_KEY: str = Field(env="SECRET_KEY")
    
    # CORS
    ALLOWED_HOSTS: List[str] = Field(default=["*"], env="ALLOWED_HOSTS")
    
    # Database
    DATABASE_URL: str = "mysql+aiomysql://root:Password123@localhost:3306/knowledge_base" #Field(env="DATABASE_URL")
    MYSQL_ROOT_PASSWORD: str = Field(env="MYSQL_ROOT_PASSWORD")
    MYSQL_DATABASE: str = Field(env="MYSQL_DATABASE")
    MYSQL_USER: str = Field(env="MYSQL_USER")
    MYSQL_PASSWORD: str = Field(env="MYSQL_PASSWORD")
    
    # Vector Database (ChromaDB)
    CHROMA_PERSIST_DIRECTORY: str = Field(default="./chroma_db", env="CHROMA_PERSIST_DIRECTORY")
    CHROMA_HOST: str = Field(default="localhost", env="CHROMA_HOST")
    CHROMA_PORT: int = Field(default=8001, env="CHROMA_PORT")
    
    # Authentication Service
    AUTH_SERVICE_URL: str = Field(env="AUTH_SERVICE_URL")
    AUTH_SECRET_KEY: str = Field(env="AUTH_SECRET_KEY")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, env="ACCESS_TOKEN_EXPIRE_MINUTES")
    
    # OpenAI Configuration
    OPENAI_API_KEY: str = Field(env="OPENAI_API_KEY")
    OPENAI_MODEL: str = Field(default="gpt-4", env="OPENAI_MODEL")
    
    # Embedding Configuration
    EMBEDDING_MODEL: str = Field(default="BAAI/bge-base-en-v1.5", env="EMBEDDING_MODEL")
    EMBEDDING_DEVICE: str = Field(default="cpu", env="EMBEDDING_DEVICE")
    CHUNK_SIZE: int = Field(default=512, env="CHUNK_SIZE")
    CHUNK_OVERLAP: int = Field(default=50, env="CHUNK_OVERLAP")
    
    # File Upload Configuration
    MAX_FILE_SIZE: int = Field(default=50, env="MAX_FILE_SIZE")  # MB
    UPLOAD_DIR: str = Field(default="./uploads", env="UPLOAD_DIR")
    SUPPORTED_FILE_TYPES: List[str] = Field(
        default=["pdf", "txt", "md", "docx"],
        env="SUPPORTED_FILE_TYPES"
    )
    
    # Logging
    LOG_LEVEL: str = Field(default="INFO", env="LOG_LEVEL")
    LOG_FILE: str = Field(default="./logs/app.log", env="LOG_FILE")
    
    # Vector Search Configuration
    DEFAULT_TOP_K: int = Field(default=5, env="DEFAULT_TOP_K")
    SIMILARITY_THRESHOLD: float = Field(default=0.7, env="SIMILARITY_THRESHOLD")
    
    # Rate Limiting
    REQUESTS_PER_MINUTE: int = Field(default=60, env="REQUESTS_PER_MINUTE")
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Create directories if they don't exist
        Path(self.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
        Path(self.CHROMA_PERSIST_DIRECTORY).mkdir(parents=True, exist_ok=True)


# Global settings instance
settings = Settings()


class DatabaseConfig:
    """Database configuration helper."""
    
    @staticmethod
    def get_database_url() -> str:
        """Get the database URL."""
        return settings.DATABASE_URL
    
    @staticmethod
    def get_mysql_config() -> dict:
        """Get MySQL configuration."""
        return {
            "host": "localhost",
            "port": 3306,
            "user": settings.MYSQL_USER,
            "password": settings.MYSQL_PASSWORD,
            "database": settings.MYSQL_DATABASE,
        }


class VectorStoreConfig:
    """Vector store configuration helper."""
    
    @staticmethod
    def get_chroma_config() -> dict:
        """Get ChromaDB configuration."""
        return {
            "host": settings.CHROMA_HOST,
            "port": settings.CHROMA_PORT,
            "persist_directory": settings.CHROMA_PERSIST_DIRECTORY,
        }


class EmbeddingConfig:
    """Embedding configuration helper."""
    
    @staticmethod
    def get_embedding_config() -> dict:
        """Get embedding model configuration."""
        return {
            "model_name": settings.EMBEDDING_MODEL,
            "device": settings.EMBEDDING_DEVICE,
            "chunk_size": settings.CHUNK_SIZE,
            "chunk_overlap": settings.CHUNK_OVERLAP,
        }


# Configuration instances
database_config = DatabaseConfig()
vector_store_config = VectorStoreConfig()
embedding_config = EmbeddingConfig()