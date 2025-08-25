-- Database initialization script for MySQL
-- This script will be executed when the MySQL container starts

-- Create database if it doesn't exist
CREATE DATABASE IF NOT EXISTS knowledge_base CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Create user if it doesn't exist
CREATE USER IF NOT EXISTS 'kb_user'@'%' IDENTIFIED BY 'kb_password';

-- Grant privileges
GRANT ALL PRIVILEGES ON knowledge_base.* TO 'kb_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON knowledge_base.* TO 'kb_user'@'%';

-- Flush privileges
FLUSH PRIVILEGES;

-- Use the knowledge_base database
USE knowledge_base;

-- Create indexes for better performance (will be created by SQLAlchemy, but good to have as backup)

-- Index on knowledge_bases for user queries
CREATE INDEX IF NOT EXISTS idx_kb_user_id ON knowledge_bases(user_id);
CREATE INDEX IF NOT EXISTS idx_kb_name ON knowledge_bases(name);

-- Index on data_sources for knowledge base queries
CREATE INDEX IF NOT EXISTS idx_ds_kb_id ON data_sources(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_ds_category ON data_sources(category);

-- Index on documents for data source queries
CREATE INDEX IF NOT EXISTS idx_doc_ds_id ON documents(data_source_id);
CREATE INDEX IF NOT EXISTS idx_doc_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_doc_hash ON documents(content_hash);

-- Index on chat_sessions for user queries
CREATE INDEX IF NOT EXISTS idx_chat_user_id ON chat_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_chat_kb_id ON chat_sessions(knowledge_base_id);

-- Index on chat_messages for session queries
CREATE INDEX IF NOT EXISTS idx_msg_session_id ON chat_messages(chat_session_id);
CREATE INDEX IF NOT EXISTS idx_msg_created_at ON chat_messages(created_at);

-- Index on user_interactions for analytics
CREATE INDEX IF NOT EXISTS idx_interaction_user_id ON user_interactions(user_id);
CREATE INDEX IF NOT EXISTS idx_interaction_action ON user_interactions(action);
CREATE INDEX IF NOT EXISTS idx_interaction_created_at ON user_interactions(created_at);

-- Index on document_chunks for document queries
CREATE INDEX IF NOT EXISTS idx_chunk_doc_id ON document_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunk_hash ON document_chunks(content_hash);