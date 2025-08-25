# 🧠 Knowledge Base FastAPI Application

A production-grade FastAPI application for building intelligent knowledge bases with vector search capabilities, document processing, and AI-powered chat functionality.

## ✨ Features

- **Knowledge Base Management**: Create and manage multiple knowledge bases
- **Data Source Organization**: Organize documents by categories (math, science, history, etc.)
- **Document Processing**: Support for PDF, TXT, MD, DOCX files with automatic text extraction
- **Vector Search**: Fast similarity search using ChromaDB and advanced embeddings
- **AI Chat**: GPT-powered conversations with knowledge base context
- **Authentication**: Secure API with external auth service integration
- **Scalable Architecture**: Production-ready with proper error handling and logging
- **Interactive UI**: Gradio-based testing interface

## 🏗️ Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Gradio UI     │────│   FastAPI App    │────│   Auth Service  │
│   (Port 7860)   │    │   (Port 8000)    │    │   (Port 8001)   │
└─────────────────┘    └──────────────────┘    └─────────────────┘
                              │
                    ┌─────────┼─────────┐
                    │                   │
            ┌───────▼────────┐  ┌──────▼──────┐
            │   MySQL DB     │  │  ChromaDB   │
            │   (Port 3306)  │  │ (Port 8001) │
            └────────────────┘  └─────────────┘
```

## 🚀 Quick Start

### Prerequisites

- Python 3.9+
- Docker and Docker Compose
- MySQL (via Docker)
- OpenAI API key

### 1. Setup Project

```bash
# Clone or create project directory
mkdir knowledge-base-api
cd knowledge-base-api

# Run the setup script
python setup.py

# This creates all necessary directories and files
```

### 2. Install Dependencies

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Environment

Update `.env` file with your settings:

```env
# Database Configuration
DATABASE_URL=mysql://kb_user:kb_password@localhost:3306/knowledge_base
MYSQL_ROOT_PASSWORD=your_root_password
MYSQL_DATABASE=knowledge_base
MYSQL_USER=kb_user
MYSQL_PASSWORD=kb_password

# Authentication Service
AUTH_SERVICE_URL=http://localhost:8001
AUTH_SECRET_KEY=your-super-secret-auth-key

# OpenAI Configuration
OPENAI_API_KEY=your-openai-api-key-here
OPENAI_MODEL=gpt-4

# Application Configuration
SECRET_KEY=your-super-secret-key-change-in-production
DEBUG=True
```

### 4. Start Services

```bash
# Start databases
docker-compose up -d

# Wait for services to be ready
sleep 30

# Start the FastAPI application
python -m app.main
```

### 5. Start Gradio UI (Optional)

```bash
# In a new terminal
python ui/gradio_app.py
```

## 📚 API Documentation

Once the application is running, visit:

- **API Documentation**: http://localhost:8000/docs
- **Alternative Docs**: http://localhost:8000/redoc
- **Gradio UI**: http://localhost:7860
- **Health Check**: http://localhost:8000/health

## 🔧 Configuration

### Embedding Models

Choose the best embedding model for your use case:

```env
# Best accuracy for English
EMBEDDING_MODEL=BAAI/bge-base-en-v1.5

# Lightweight and fast
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# Multilingual support
EMBEDDING_MODEL=intfloat/multilingual-e5-base
```

### Vector Database

ChromaDB configuration:

```env
CHROMA_PERSIST_DIRECTORY=./chroma_db
CHROMA_HOST=localhost
CHROMA_PORT=8001
```

### File Processing

```env
MAX_FILE_SIZE=50  # MB
CHUNK_SIZE=512    # tokens
CHUNK_OVERLAP=50  # tokens
SUPPORTED_FILE_TYPES=pdf,txt,md,docx
```

## 🔑 Authentication

The application uses an external authentication service. Set up your auth service endpoints:

```env
AUTH_SERVICE_URL=http://your-auth-service:8001
```

The auth service should provide a `/auth/verify` endpoint that accepts:

```json
POST /auth/verify
{
    "token": "bearer-token"
}

Response:
{
    "user_id": "user123",
    "user_info": {
        "email": "user@example.com",
        "permissions": ["read", "write"]
    }
}
```

For testing, you can disable authentication by modifying the middleware or use the provided test token.

## 📖 Usage Guide

### 1. Create Knowledge Base

```python
import httpx

async def create_kb():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/knowledge-bases/",
            headers={"Authorization": "Bearer your-token"},
            json={
                "name": "My Knowledge Base",
                "description": "A collection of documents"
            }
        )
        return response.json()
```

### 2. Create Data Source

```python
async def create_data_source(kb_id):
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/data-sources/",
            headers={"Authorization": "Bearer your-token"},
            json={
                "name": "Math Documents",
                "category": "mathematics",
                "description": "Mathematical formulas and concepts",
                "knowledge_base_id": kb_id
            }
        )
        return response.json()
```

### 3. Upload Document

```python
async def upload_document(data_source_id, file_path):
    async with httpx.AsyncClient() as client:
        with open(file_path, 'rb') as f:
            files = {"file": (file_path, f)}
            headers = {"Authorization": "Bearer your-token"}
            response = await client.post(
                f"http://localhost:8000/api/v1/documents/upload?data_source_id={data_source_id}",
                headers=headers,
                files=files
            )
        return response.json()
```

### 4. Sync Documents

```python
async def sync_documents(document_ids, kb_id):
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/documents/sync",
            headers={"Authorization": "Bearer your-token"},
            json={
                "document_ids": document_ids,
                "knowledge_base_id": kb_id
            }
        )
        return response.json()
```

### 5. Chat with Knowledge Base

```python
async def chat_with_kb(message, session_id):
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/chat/message",
            headers={"Authorization": "Bearer your-token"},
            json={
                "message": message,
                "chat_session_id": session_id,
                "use_context": True,
                "top_k": 5
            }
        )
        return response.json()
```

## 🏗️ Project Structure

```
knowledge-base-api/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── endpoints/
│   │       │   ├── knowledge_bases.py
│   │       │   ├── data_sources.py
│   │       │   ├── documents.py
│   │       │   ├── chat.py
│   │       │   ├── search.py
│   │       │   └── health.py
│   │       └── router.py
│   ├── core/
│   │   ├── config.py
│   │   └── logging.py
│   ├── db/
│   │   └── database.py
│   ├── middleware/
│   │   └── auth.py
│   ├── models/
│   │   └── knowledge_base.py
│   ├── schemas/
│   │   └── knowledge_base.py
│   ├── services/
│   │   ├── vector_store.py
│   │   ├── document_service.py
│   │   └── chat_service.py
│   ├── utils/
│   │   └── text_processing.py
│   └── main.py
├── ui/
│   └── gradio_app.py
├── uploads/
├── logs/
├── tests/
├── docker-compose.yml
├── requirements.txt
├── setup.py
├── .env
└── README.md
```

## 🧪 Testing

### Running Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio httpx

# Run tests
pytest tests/

# Run with coverage
pytest --cov=app tests/
```

### Manual Testing with Gradio UI

1. Start the application: `python -m app.main`
2. Start Gradio UI: `python ui/gradio_app.py`
3. Open http://localhost:7860
4. Follow the step-by-step instructions in the UI

### API Testing with cURL

```bash
# Health check
curl http://localhost:8000/health

# Create knowledge base
curl -X POST http://localhost:8000/api/v1/knowledge-bases/ \
  -H "Authorization: Bearer test-token" \
  -H "Content-Type: application/json" \
  -d '{"name": "Test KB", "description": "Test knowledge base"}'

# Upload document
curl -X POST http://localhost:8000/api/v1/documents/upload?data_source_id=YOUR_DS_ID \
  -H "Authorization: Bearer test-token" \
  -F "file=@/path/to/document.pdf"
```

## 🚀 Deployment

### Docker Deployment

1. Build the application image:
```bash
docker build -t knowledge-base-api .
```

2. Update docker-compose.yml for production:
```yaml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DEBUG=False
      - DATABASE_URL=mysql://kb_user:kb_password@mysql:3306/knowledge_base
    depends_on:
      - mysql
      - chromadb

  mysql:
    image: mysql:8.0
    environment:
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD}
      MYSQL_DATABASE: ${MYSQL_DATABASE}
      MYSQL_USER: ${MYSQL_USER}
      MYSQL_PASSWORD: ${MYSQL_PASSWORD}
    volumes:
      - mysql_data:/var/lib/mysql

  chromadb:
    image: chromadb/chroma:latest
    volumes:
      - chroma_data:/chroma/chroma

volumes:
  mysql_data:
  chroma_data:
```

3. Deploy:
```bash
docker-compose up -d
```

### Production Considerations

- Use a proper secret management system
- Configure proper logging and monitoring
- Set up database backups
- Use a reverse proxy (nginx) for SSL termination
- Configure environment-specific settings
- Set up health checks and auto-scaling

## 📊 Performance Optimization

### Database Optimization

- Add proper indexes on frequently queried columns
- Use connection pooling
- Configure MySQL for your workload
- Consider read replicas for scaling

### Vector Store Optimization

- Choose appropriate embedding model for your use case
- Tune chunk size and overlap for your documents
- Consider multiple collections for different data types
- Monitor ChromaDB performance and memory usage

### Application Optimization

- Use async/await properly
- Implement caching where appropriate
- Monitor API response times
- Use background tasks for heavy operations

## 🔍 Monitoring and Logging

### Logs Location

- Application logs: `logs/app.log`
- Error logs: `logs/app_error.log`
- Access logs: Configure via uvicorn

### Health Checks

- Application: `GET /health`
- Database: `GET /api/v1/health/database`
- Vector store: `GET /api/v1/health/vector-store`

### Metrics to Monitor

- API response times
- Document processing times
- Vector search performance
- Database connection pool usage
- Memory and CPU usage
- Storage usage

## 🛠️ Troubleshooting

### Common Issues

1. **Database Connection Errors**
   ```bash
   # Check if MySQL is running
   docker ps | grep mysql
   
   # Check database connectivity
   mysql -h localhost -u kb_user -p knowledge_base
   ```

2. **Vector Store Issues**
   ```bash
   # Check ChromaDB status
   curl http://localhost:8001/api/v1/heartbeat
   
   # Clear ChromaDB data
   rm -rf chroma_db/
   ```

3. **File Upload Issues**
   - Check file permissions in uploads/ directory
   - Verify file size limits
   - Check supported file types

4. **Authentication Issues**
   - Verify auth service is running
   - Check token format and expiration
   - Review middleware logs

### Debug Mode

Enable debug mode for detailed logging:

```env
DEBUG=True
LOG_LEVEL=DEBUG
```

## 📝 API Reference

### Knowledge Bases

- `POST /api/v1/knowledge-bases/` - Create knowledge base
- `GET /api/v1/knowledge-bases/` - List knowledge bases
- `GET /api/v1/knowledge-bases/{id}` - Get knowledge base
- `PUT /api/v1/knowledge-bases/{id}` - Update knowledge base
- `DELETE /api/v1/knowledge-bases/{id}` - Delete knowledge base
- `GET /api/v1/knowledge-bases/{id}/stats` - Get statistics

### Data Sources

- `POST /api/v1/data-sources/` - Create data source
- `GET /api/v1/data-sources/` - List data sources
- `GET /api/v1/data-sources/{id}` - Get data source
- `PUT /api/v1/data-sources/{id}` - Update data source
- `DELETE /api/v1/data-sources/{id}` - Delete data source

### Documents

- `POST /api/v1/documents/upload` - Upload document
- `POST /api/v1/documents/sync` - Sync documents to vector store
- `GET /api/v1/documents/` - List documents
- `GET /api/v1/documents/{id}` - Get document
- `DELETE /api/v1/documents/{id}` - Delete document

### Chat

- `POST /api/v1/chat/sessions` - Create chat session
- `GET /api/v1/chat/sessions` - List chat sessions
- `POST /api/v1/chat/message` - Send message
- `GET /api/v1/chat/history/{session_id}` - Get chat history
- `DELETE /api/v1/chat/sessions/{id}` - Delete chat session

### Search

- `POST /api/v1/search/` - Search knowledge base

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License. See LICENSE file for details.

## 🙋‍♂️ Support

For support and questions:

- Create an issue on GitHub
- Check the troubleshooting section
- Review API documentation
- Test with the Gradio UI

## 🔗 Related Projects

- [ChromaDB](https://github.com/chroma-core/chroma) - Vector database
- [FastAPI](https://github.com/tiangolo/fastapi) - Web framework
- [Gradio](https://github.com/gradio-app/gradio) - ML web interfaces
- [Sentence Transformers](https://github.com/UKPLab/sentence-transformers) - Embeddings

---

**Built with ❤️ using FastAPI, ChromaDB, and modern Python practices.**