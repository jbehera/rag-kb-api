"""
Database configuration and session management using SQLAlchemy.
"""

from typing import AsyncGenerator
from sqlalchemy import create_engine, MetaData
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from loguru import logger

from app.core.config import settings


# Create the SQLAlchemy engine
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=300,
    echo=settings.DEBUG
)

# Create async engine for async operations
async_engine = create_async_engine(
    settings.DATABASE_URL, #.replace("mysql://", "mysql+aiomysql://"),
    pool_pre_ping=True,
    pool_recycle=300,
    echo=settings.DEBUG
)

# Create session factories
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# Create base class for models
Base = declarative_base()

# Metadata for migrations
metadata = MetaData()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency to get database session.
    
    Yields:
        AsyncSession: Database session
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception as e:
            logger.error(f"Database session error: {e}")
            await session.rollback()
            raise
        finally:
            await session.close()


def get_sync_db():
    """
    Get synchronous database session.
    
    Returns:
        Session: Database session
    """
    db = SessionLocal()
    try:
        return db
    finally:
        db.close()


async def init_db():
    """Initialize database tables."""
    try:
        # Import all models to ensure they are registered with SQLAlchemy
        # from app.models import (
        #     knowledge_base, data_source, document, 
        #     chat_session, chat_message, user_interaction
        # )
        from app.models import knowledge_base
        
        # Create all tables
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        
        logger.info("✅ Database tables created successfully")
        
    except Exception as e:
        logger.error(f"❌ Error creating database tables: {e}")
        raise


async def close_db():
    """Close database connections."""
    try:
        await async_engine.dispose()
        engine.dispose()
        logger.info("✅ Database connections closed")
    except Exception as e:
        logger.error(f"❌ Error closing database connections: {e}")


class DatabaseManager:
    """Database management utilities."""
    
    @staticmethod
    async def check_connection() -> bool:
        """
        Check database connection.
        
        Returns:
            bool: True if connection is successful
        """
        try:
            async with AsyncSessionLocal() as session:
                await session.execute("SELECT 1")
                return True
        except Exception as e:
            logger.error(f"Database connection check failed: {e}")
            return False
    
    @staticmethod
    async def get_table_count() -> int:
        """
        Get the number of tables in the database.
        
        Returns:
            int: Number of tables
        """
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    "SELECT COUNT(*) FROM information_schema.tables "
                    "WHERE table_schema = DATABASE()"
                )
                return result.scalar()
        except Exception as e:
            logger.error(f"Error getting table count: {e}")
            return 0
    
    @staticmethod
    async def execute_raw_sql(sql: str, params: dict = None):
        """
        Execute raw SQL query.
        
        Args:
            sql: SQL query string
            params: Query parameters
            
        Returns:
            Query result
        """
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(sql, params or {})
                await session.commit()
                return result
        except Exception as e:
            logger.error(f"Error executing raw SQL: {e}")
            raise


# Global database manager instance
db_manager = DatabaseManager()