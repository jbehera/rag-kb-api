"""
Gradio UI for testing the Knowledge Base API.
"""

import gradio as gr
import httpx
import json
import asyncio
from typing import List, Dict, Any, Optional
from pathlib import Path

# Configuration
API_BASE_URL = "http://localhost:8000/api/v1"
DEFAULT_TOKEN = "test-token-123"  # For testing purposes


class KnowledgeBaseUI:
    """Gradio UI for Knowledge Base API testing."""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=API_BASE_URL,
            timeout=30.0
        )
        self.current_kb_id = None
        self.current_session_id = None
        self.token = DEFAULT_TOKEN
    
    def get_headers(self) -> Dict[str, str]:
        """Get request headers with authentication."""
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
    
    async def create_knowledge_base(self, name: str, description: str) -> str:
        """Create a new knowledge base."""
        try:
            response = await self.client.post(
                "/knowledge-bases/",
                headers=self.get_headers(),
                json={
                    "name": name,
                    "description": description
                }
            )
            
            if response.status_code == 201:
                data = response.json()
                self.current_kb_id = data["id"]
                return f"✅ Knowledge Base created successfully!\nID: {data['id']}\nName: {data['name']}"
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error creating knowledge base: {str(e)}"
    
    async def list_knowledge_bases(self) -> str:
        """List all knowledge bases."""
        try:
            response = await self.client.get(
                "/knowledge-bases/",
                headers=self.get_headers()
            )
            
            if response.status_code == 200:
                data = response.json()
                if not data:
                    return "No knowledge bases found."
                
                result = "📚 Knowledge Bases:\n\n"
                for kb in data:
                    result += f"• {kb['name']} (ID: {kb['id']})\n"
                    result += f"  Description: {kb['description'] or 'No description'}\n"
                    result += f"  Data Sources: {kb.get('data_sources_count', 0)}\n"
                    result += f"  Documents: {kb.get('documents_count', 0)}\n"
                    result += f"  Created: {kb['created_at']}\n\n"
                
                return result
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error listing knowledge bases: {str(e)}"
    
    async def create_data_source(self, kb_id: str, name: str, category: str, description: str) -> str:
        """Create a data source."""
        try:
            if not kb_id:
                return "❌ Please provide a Knowledge Base ID"
            
            response = await self.client.post(
                "/data-sources/",
                headers=self.get_headers(),
                json={
                    "name": name,
                    "category": category,
                    "description": description,
                    "knowledge_base_id": kb_id
                }
            )
            
            if response.status_code == 201:
                data = response.json()
                return f"✅ Data Source created successfully!\nID: {data['id']}\nName: {data['name']}\nCategory: {data['category']}"
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error creating data source: {str(e)}"
    
    async def upload_document(self, file_path: str, data_source_id: str) -> str:
        """Upload a document to a data source."""
        try:
            if not file_path or not data_source_id:
                return "❌ Please provide both file path and data source ID"
            
            file_path = Path(file_path)
            if not file_path.exists():
                return f"❌ File not found: {file_path}"
            
            with open(file_path, 'rb') as f:
                files = {"file": (file_path.name, f, "application/octet-stream")}
                headers = {"Authorization": f"Bearer {self.token}"}
                
                response = await self.client.post(
                    f"/documents/upload?data_source_id={data_source_id}",
                    headers=headers,
                    files=files
                )
            
            if response.status_code == 201:
                data = response.json()
                return f"✅ Document uploaded successfully!\nDocument ID: {data['document_id']}\nFilename: {data['filename']}\nStatus: {data['status']}"
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error uploading document: {str(e)}"
    
    async def sync_documents(self, document_ids: str, kb_id: str) -> str:
        """Sync documents to vector store."""
        try:
            if not document_ids or not kb_id:
                return "❌ Please provide document IDs and knowledge base ID"
            
            # Parse comma-separated document IDs
            doc_id_list = [doc_id.strip() for doc_id in document_ids.split(",")]
            
            response = await self.client.post(
                "/documents/sync",
                headers=self.get_headers(),
                json={
                    "document_ids": doc_id_list,
                    "knowledge_base_id": kb_id
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                result = f"✅ Sync completed!\n"
                result += f"Success: {data['success_count']}\n"
                result += f"Failed: {data['failed_count']}\n\n"
                
                for res in data['results']:
                    result += f"Document {res['document_id']}: {res['status']}\n"
                    if res.get('message'):
                        result += f"  Message: {res['message']}\n"
                
                return result
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error syncing documents: {str(e)}"
    
    async def create_chat_session(self, kb_id: str, session_name: str) -> str:
        """Create a chat session."""
        try:
            if not kb_id or not session_name:
                return "❌ Please provide knowledge base ID and session name"
            
            response = await self.client.post(
                "/chat/sessions",
                headers=self.get_headers(),
                json={
                    "name": session_name,
                    "knowledge_base_id": kb_id
                }
            )
            
            if response.status_code == 201:
                data = response.json()
                self.current_session_id = data['session_id']
                return f"✅ Chat session created successfully!\nSession ID: {data['session_id']}\nName: {data['name']}"
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error creating chat session: {str(e)}"
    
    async def send_message(self, message: str, session_id: str, use_context: bool = True) -> str:
        """Send a chat message."""
        try:
            if not message or not session_id:
                return "❌ Please provide both message and session ID"
            
            response = await self.client.post(
                "/chat/message",
                headers=self.get_headers(),
                json={
                    "message": message,
                    "chat_session_id": session_id,
                    "use_context": use_context
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                result = f"🤖 Assistant Response:\n{data['assistant_response']}\n\n"
                
                if data.get('context_documents'):
                    result += f"📄 Context Documents ({len(data['context_documents'])}):\n"
                    for doc in data['context_documents'][:3]:  # Show first 3
                        result += f"• {doc.get('filename', 'Unknown')} (Score: {doc.get('score', 0):.3f})\n"
                
                result += f"\n⏱️ Response Time: {data['response_time']:.2f}s"
                return result
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error sending message: {str(e)}"
    
    async def search_knowledge_base(self, query: str, kb_id: str, top_k: int = 5) -> str:
        """Search the knowledge base."""
        try:
            if not query or not kb_id:
                return "❌ Please provide both query and knowledge base ID"
            
            response = await self.client.post(
                "/search/",
                headers=self.get_headers(),
                json={
                    "query": query,
                    "knowledge_base_id": kb_id,
                    "top_k": top_k
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                
                if not data['results']:
                    return "No results found."
                
                result = f"🔍 Search Results for: '{query}'\n\n"
                
                for i, res in enumerate(data['results'], 1):
                    result += f"{i}. Score: {res['score']:.3f}\n"
                    result += f"   Document: {res['document_name']}\n"
                    result += f"   Category: {res['data_source_category']}\n"
                    result += f"   Content: {res['content'][:200]}...\n\n"
                
                result += f"Total Results: {data['total_count']}\n"
                result += f"Response Time: {data['response_time']:.2f}s"
                
                return result
            else:
                return f"❌ Error: {response.status_code} - {response.text}"
                
        except Exception as e:
            return f"❌ Error searching: {str(e)}"


def create_gradio_app():
    """Create and configure the Gradio application."""
    
    ui = KnowledgeBaseUI()
    
    with gr.Blocks(
        title="Knowledge Base API Test Interface",
        theme=gr.themes.Soft(),
        css="""
        .container { max-width: 1200px; margin: auto; }
        .header { text-align: center; margin-bottom: 2rem; }
        .section { margin: 1rem 0; padding: 1rem; border: 1px solid #ddd; border-radius: 8px; }
        """
    ) as app:
        
        gr.Markdown(
            """
            # 🧠 Knowledge Base API Test Interface
            
            This interface allows you to test all the features of the Knowledge Base API.
            Make sure the API server is running on `http://localhost:8000`.
            """,
            elem_classes=["header"]
        )
        
        # Authentication section
        with gr.Row():
            token_input = gr.Textbox(
                label="🔐 API Token",
                value=DEFAULT_TOKEN,
                placeholder="Enter your API token",
                type="password"
            )
            
            def update_token(token):
                ui.token = token
                return "✅ Token updated"
            
            token_btn = gr.Button("Update Token")
            token_status = gr.Textbox(label="Status", interactive=False)
            token_btn.click(update_token, inputs=[token_input], outputs=[token_status])
        
        # Knowledge Base Management
        with gr.Tab("📚 Knowledge Bases"):
            with gr.Row():
                with gr.Column():
                    kb_name = gr.Textbox(label="Name", placeholder="My Knowledge Base")
                    kb_desc = gr.Textbox(label="Description", placeholder="Description of the knowledge base")
                    create_kb_btn = gr.Button("Create Knowledge Base", variant="primary")
                    create_kb_output = gr.Textbox(label="Result", lines=5, interactive=False)
                
                with gr.Column():
                    list_kb_btn = gr.Button("List Knowledge Bases")
                    list_kb_output = gr.Textbox(label="Knowledge Bases", lines=10, interactive=False)
            
            create_kb_btn.click(
                lambda name, desc: asyncio.run(ui.create_knowledge_base(name, desc)),
                inputs=[kb_name, kb_desc],
                outputs=[create_kb_output]
            )
            
            list_kb_btn.click(
                lambda: asyncio.run(ui.list_knowledge_bases()),
                outputs=[list_kb_output]
            )
        
        # Data Source Management
        with gr.Tab("📁 Data Sources"):
            with gr.Row():
                ds_kb_id = gr.Textbox(label="Knowledge Base ID", placeholder="Enter KB ID")
                ds_name = gr.Textbox(label="Data Source Name", placeholder="Math Documents")
                ds_category = gr.Textbox(label="Category", placeholder="mathematics")
                ds_desc = gr.Textbox(label="Description", placeholder="Mathematical documents and formulas")
            
            create_ds_btn = gr.Button("Create Data Source", variant="primary")
            create_ds_output = gr.Textbox(label="Result", lines=5, interactive=False)
            
            create_ds_btn.click(
                lambda kb_id, name, cat, desc: asyncio.run(ui.create_data_source(kb_id, name, cat, desc)),
                inputs=[ds_kb_id, ds_name, ds_category, ds_desc],
                outputs=[create_ds_output]
            )
        
        # Document Management
        with gr.Tab("📄 Documents"):
            with gr.Row():
                with gr.Column():
                    doc_file_path = gr.Textbox(label="File Path", placeholder="/path/to/document.pdf")
                    doc_ds_id = gr.Textbox(label="Data Source ID", placeholder="Enter Data Source ID")
                    upload_doc_btn = gr.Button("Upload Document", variant="primary")
                    upload_doc_output = gr.Textbox(label="Upload Result", lines=5, interactive=False)
                
                with gr.Column():
                    sync_doc_ids = gr.Textbox(label="Document IDs", placeholder="doc1,doc2,doc3")
                    sync_kb_id = gr.Textbox(label="Knowledge Base ID", placeholder="Enter KB ID")
                    sync_doc_btn = gr.Button("Sync Documents", variant="secondary")
                    sync_doc_output = gr.Textbox(label="Sync Result", lines=8, interactive=False)
            
            upload_doc_btn.click(
                lambda path, ds_id: asyncio.run(ui.upload_document(path, ds_id)),
                inputs=[doc_file_path, doc_ds_id],
                outputs=[upload_doc_output]
            )
            
            sync_doc_btn.click(
                lambda doc_ids, kb_id: asyncio.run(ui.sync_documents(doc_ids, kb_id)),
                inputs=[sync_doc_ids, sync_kb_id],
                outputs=[sync_doc_output]
            )
        
        # Chat Interface
        with gr.Tab("💬 Chat"):
            with gr.Row():
                chat_kb_id = gr.Textbox(label="Knowledge Base ID", placeholder="Enter KB ID")
                chat_session_name = gr.Textbox(label="Session Name", placeholder="My Chat Session")
                create_chat_btn = gr.Button("Create Chat Session")
                create_chat_output = gr.Textbox(label="Result", lines=3, interactive=False)
            
            create_chat_btn.click(
                lambda kb_id, name: asyncio.run(ui.create_chat_session(kb_id, name)),
                inputs=[chat_kb_id, chat_session_name],
                outputs=[create_chat_output]
            )
            
            with gr.Row():
                with gr.Column():
                    chat_message = gr.Textbox(label="Your Message", placeholder="Ask a question...")
                    chat_session_id = gr.Textbox(label="Chat Session ID", placeholder="Enter Session ID")
                    use_context = gr.Checkbox(label="Use Knowledge Base Context", value=True)
                    send_msg_btn = gr.Button("Send Message", variant="primary")
                
                with gr.Column():
                    chat_output = gr.Textbox(label="Chat Response", lines=15, interactive=False)
            
            send_msg_btn.click(
                lambda msg, session_id, use_ctx: asyncio.run(ui.send_message(msg, session_id, use_ctx)),
                inputs=[chat_message, chat_session_id, use_context],
                outputs=[chat_output]
            )
        
        # Search Interface
        with gr.Tab("🔍 Search"):
            with gr.Row():
                with gr.Column():
                    search_query = gr.Textbox(label="Search Query", placeholder="What would you like to find?")
                    search_kb_id = gr.Textbox(label="Knowledge Base ID", placeholder="Enter KB ID")
                    search_top_k = gr.Slider(label="Number of Results", minimum=1, maximum=20, value=5, step=1)
                    search_btn = gr.Button("Search", variant="primary")
                
                with gr.Column():
                    search_output = gr.Textbox(label="Search Results", lines=20, interactive=False)
            
            search_btn.click(
                lambda query, kb_id, top_k: asyncio.run(ui.search_knowledge_base(query, kb_id, int(top_k))),
                inputs=[search_query, search_kb_id, search_top_k],
                outputs=[search_output]
            )
        
        # Instructions
        with gr.Tab("📋 Instructions"):
            gr.Markdown(
                """
                ## How to Use This Interface
                
                ### 1. Authentication
                - Update the API token if needed (default token is for testing)
                
                ### 2. Create Knowledge Base
                - Go to "Knowledge Bases" tab
                - Enter name and description
                - Click "Create Knowledge Base"
                - Note down the Knowledge Base ID from the result
                
                ### 3. Create Data Source
                - Go to "Data Sources" tab
                - Enter the Knowledge Base ID from step 2
                - Enter name, category (e.g., "mathematics", "science"), and description
                - Click "Create Data Source"
                - Note down the Data Source ID from the result
                
                ### 4. Upload Documents
                - Go to "Documents" tab
                - Enter full path to your document file (PDF, TXT, MD, or DOCX)
                - Enter the Data Source ID from step 3
                - Click "Upload Document"
                - Note down the Document ID from the result
                
                ### 5. Sync Documents
                - In "Documents" tab, enter the Document ID(s) from step 4
                - Enter the Knowledge Base ID
                - Click "Sync Documents" to process and vectorize the documents
                
                ### 6. Create Chat Session
                - Go to "Chat" tab
                - Enter the Knowledge Base ID and a session name
                - Click "Create Chat Session"
                - Note down the Chat Session ID
                
                ### 7. Chat with Knowledge Base
                - Enter your message and the Chat Session ID
                - Enable "Use Knowledge Base Context" for AI responses with context
                - Click "Send Message"
                
                ### 8. Search Knowledge Base
                - Go to "Search" tab
                - Enter your search query and Knowledge Base ID
                - Adjust number of results if needed
                - Click "Search"
                
                ### Supported File Types
                - PDF (.pdf)
                - Text files (.txt)
                - Markdown (.md)
                - Word documents (.docx)
                
                ### Tips
                - Keep the Knowledge Base ID, Data Source ID, and Session ID handy
                - Make sure documents are synced before chatting or searching
                - Use descriptive names and categories for better organization
                """
            )
    
    return app


if __name__ == "__main__":
    app = create_gradio_app()
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        debug=True
    )