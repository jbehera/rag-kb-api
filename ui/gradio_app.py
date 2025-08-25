"""
Gradio UI for testing the Knowledge Base API (fixed async + full CRUD).
"""

import traceback
import gradio as gr
import httpx
import asyncio
from typing import List, Dict, Any, Optional
from pathlib import Path
import atexit

# Configuration
API_BASE_URL = "http://localhost:8000/api/v1"
DEFAULT_TOKEN = "test-token-123"  # For testing purposes


class KnowledgeBaseUI:
    """Gradio UI for Knowledge Base API testing (async-safe)."""

    def __init__(self):
        # Create a persistent AsyncClient (one per app lifetime)
        # Do NOT pass event loop here; httpx will bind at first use.
        self.client = httpx.AsyncClient(
            base_url=API_BASE_URL,
            timeout=None
        )
        self.current_kb_id: Optional[str] = None
        self.current_session_id: Optional[str] = None
        self.token: str = DEFAULT_TOKEN

    async def close(self):
        if self.client:
            await self.client.aclose()

    def get_headers(self) -> Dict[str, str]:
        """Get request headers with authentication."""
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    # ------------------------
    # Knowledge Base Endpoints
    # ------------------------

    async def create_knowledge_base(self, name: str, description: str) -> str:
        """Create a new knowledge base."""
        try:
            resp = await self.client.post(
                "/knowledge-bases/",
                headers=self.get_headers(),
                json={"name": name, "description": description},
            )
            if resp.status_code == 201:
                data = resp.json()
                self.current_kb_id = data["id"]
                return (
                    "✅ Knowledge Base created successfully!\n"
                    f"ID: {data['id']}\nName: {data['name']}"
                )
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error creating knowledge base: {e}"

    async def list_knowledge_bases(self) -> str:
        """List all knowledge bases."""
        try:
            resp = await self.client.get("/knowledge-bases/", headers=self.get_headers())
            if resp.status_code == 200:
                data = resp.json()
                if not data:
                    return "No knowledge bases found."

                lines = ["📚 Knowledge Bases:\n"]
                for kb in data:
                    lines.append(f"• {kb['name']} (ID: {kb['id']})")
                    lines.append(f"  Description: {kb.get('description') or 'No description'}")
                    lines.append(f"  Data Sources: {kb.get('data_sources_count', 0)}")
                    lines.append(f"  Documents: {kb.get('documents_count', 0)}")
                    lines.append(f"  Created: {kb.get('created_at', 'n/a')}\n")
                return "\n".join(lines)
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error listing knowledge bases: {e}"

    async def get_knowledge_base(self, kb_id: str) -> str:
        """Get a specific knowledge base."""
        try:
            if not kb_id:
                return "❌ Please provide a Knowledge Base ID"
            resp = await self.client.get(f"/knowledge-bases/{kb_id}", headers=self.get_headers())
            if resp.status_code == 200:
                kb = resp.json()
                lines = [
                    "📘 Knowledge Base:",
                    f"ID: {kb['id']}",
                    f"Name: {kb['name']}",
                    f"Description: {kb.get('description') or 'No description'}",
                    f"Active: {kb.get('is_active', True)}",
                    f"Data Sources: {kb.get('data_sources_count', 0)}",
                    f"Documents: {kb.get('documents_count', 0)}",
                    f"Created: {kb.get('created_at', 'n/a')}",
                    f"Updated: {kb.get('updated_at', 'n/a')}",
                ]
                return "\n".join(lines)
            elif resp.status_code == 404:
                return "❌ Knowledge base not found"
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error fetching knowledge base: {e}"

    async def update_knowledge_base(self, kb_id: str, name: str, description: str, is_active: bool) -> str:
        """Update a knowledge base."""
        try:
            if not kb_id:
                return "❌ Please provide a Knowledge Base ID"

            payload: Dict[str, Any] = {}
            if name is not None and name != "":
                payload["name"] = name
            if description is not None and description != "":
                payload["description"] = description
            if is_active is not None:
                payload["is_active"] = is_active

            if not payload:
                return "ℹ️ Nothing to update"

            resp = await self.client.put(
                f"/knowledge-bases/{kb_id}",
                headers=self.get_headers(),
                json=payload,
            )
            if resp.status_code == 200:
                kb = resp.json()
                return (
                    "✅ Knowledge Base updated!\n"
                    f"ID: {kb['id']}\nName: {kb['name']}\nActive: {kb.get('is_active', True)}"
                )
            elif resp.status_code == 404:
                return "❌ Knowledge base not found"
            elif resp.status_code == 400:
                return f"❌ Validation error: {resp.text}"
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error updating knowledge base: {e}"

    async def delete_knowledge_base(self, kb_id: str) -> str:
        """Delete a knowledge base."""
        try:
            if not kb_id:
                return "❌ Please provide a Knowledge Base ID"
            resp = await self.client.delete(
                f"/knowledge-bases/{kb_id}",
                headers=self.get_headers(),
            )
            if resp.status_code == 204:
                return "✅ Knowledge Base deleted."
            elif resp.status_code == 404:
                return "❌ Knowledge base not found"
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error deleting knowledge base: {e}"

    # ---------------------
    # Data Source Endpoints
    # ---------------------

    async def create_data_source(self, kb_id: str, name: str, category: str, description: str) -> str:
        """Create a data source."""
        try:
            if not kb_id:
                return "❌ Please provide a Knowledge Base ID"

            resp = await self.client.post(
                "/data-sources/",
                headers=self.get_headers(),
                json={
                    "name": name,
                    "category": category,
                    "description": description,
                    "knowledge_base_id": kb_id,
                },
            )

            if resp.status_code == 201:
                data = resp.json()
                return (
                    "✅ Data Source created successfully!\n"
                    f"ID: {data['id']}\nName: {data['name']}\nCategory: {data['category']}"
                )
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error creating data source: {e}"

    # -------------------
    # Document Endpoints
    # -------------------

    async def upload_document(self, file_path: str, data_source_id: str) -> str:
        """Upload a document to a data source."""
        try:
            if not file_path or not data_source_id:
                return "❌ Please provide both file path and data source ID"

            path = Path(file_path)
            if not path.exists():
                return f"❌ File not found: {path}"

            # For 'files', DO NOT set Content-Type; httpx will set multipart boundaries.
            headers = {"Authorization": f"Bearer {self.token}"}

            with open(path, "rb") as f:
                files = {"file": (path.name, f, "application/octet-stream")}
                data = {"data_source_id": data_source_id}  # 👈 send as form-data
                resp = await self.client.post(
                    "/documents/upload",
                    headers=headers,
                    files=files,
                    data=data,   # 👈 important fix
                )

            if resp.status_code == 201:
                data = resp.json()
                return (
                    "✅ Document uploaded successfully!\n"
                    f"Document ID: {data.get('document_id')}\n"
                    f"Filename: {data.get('filename')}\n"
                    f"Status: {data.get('status')}"
                )
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error uploading document: {e}"

    async def sync_documents(self, document_ids: str, kb_id: str) -> str:
        """Sync documents to vector store."""
        try:
            if not document_ids or not kb_id:
                return "❌ Please provide document IDs and knowledge base ID"

            doc_id_list = [doc_id.strip() for doc_id in document_ids.split(",") if doc_id.strip()]

            resp = await self.client.post(
                "/documents/sync",
                headers=self.get_headers(),
                json={"document_ids": doc_id_list, "knowledge_base_id": kb_id},
            )

            if resp.status_code == 200:
                data = resp.json()
                lines = [
                    "✅ Sync completed!",
                    f"Success: {data.get('success_count', 0)}",
                    f"Failed: {data.get('failed_count', 0)}",
                    "",
                ]
                for res in data.get("results", []):
                    lines.append(f"Document {res.get('document_id')}: {res.get('status')}")
                    if res.get("message"):
                        lines.append(f"  Message: {res['message']}")
                return "\n".join(lines)
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error syncing documents: {e}"

    # ---------------
    # Chat Endpoints
    # ---------------

    async def create_chat_session(self, kb_id: str, session_name: str) -> str:
        """Create a chat session."""
        try:
            if not kb_id or not session_name:
                return "❌ Please provide knowledge base ID and session name"

            resp = await self.client.post(
                "/chat/sessions",
                headers=self.get_headers(),
                json={"name": session_name, "knowledge_base_id": kb_id},
            )

            if resp.status_code == 201:
                data = resp.json()
                self.current_session_id = data["session_id"]
                return (
                    "✅ Chat session created successfully!\n"
                    f"Session ID: {data['session_id']}\nName: {data['name']}"
                )
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error creating chat session: {e}"

    # async def send_message(self, message: str, session_id: str, use_context: bool = True) -> str:
    #     """Send a chat message."""
    #     try:
    #         if not message or not session_id:
    #             return "❌ Please provide both message and session ID"

    #         resp = await self.client.post(
    #             "/chat/message",
    #             headers=self.get_headers(),
    #             json={"message": message, "chat_session_id": session_id, "use_context": use_context},
    #         )

    #         if resp.status_code == 200:
    #             data = resp.json()
    #             lines = [f"🤖 Assistant Response:\n{data.get('assistant_response', '')}\n"]
    #             ctx_docs = data.get("context_documents") or []
    #             if ctx_docs:
    #                 lines.append(f"📄 Context Documents ({len(ctx_docs)}):")
    #                 for doc in ctx_docs[:3]:
    #                     fn = doc.get("filename", "Unknown")
    #                     score = doc.get("score", 0.0)
    #                     lines.append(f"• {fn} (Score: {score:.3f})")
    #             lines.append(f"\n⏱️ Response Time: {data.get('response_time', 0.0):.2f}s")
    #             return "\n".join(lines)
    #         return f"❌ Error: {resp.status_code} - {resp.text}"
    #     except Exception as e:
    #         return f"❌ Error sending message: {e}"

    
    async def _dummy_stream(self, message: str, session_id: str, use_context: bool = True):
        if not message or not session_id:
            yield "❌ Please provide both message and session ID"
            return
        for i in range(3):
            await asyncio.sleep(0.3)
            yield f"tick {i+1}: {message}"
        yield "✅ Done."


    async def send_message(self, message: str, session_id: str, use_context: bool = True):
        """Send a chat message with streaming response from backend."""
        if not message or not session_id:
            yield "❌ Please provide both message and session ID"
            return

        url = "/chat/message/stream" # Streaming endpoint

        payload = {
            "message": message,
            "chat_session_id": session_id,
            "use_context": use_context,
        }

        headers = self.get_headers()

        try:
            # async with httpx.AsyncClient(timeout=None) as client:
            async with self.client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code != 200:
                    yield f"❌ Error: {resp.status_code} - {await resp.aread()}"
                    return

                partial_text = ""
                async for line in resp.aiter_lines():
                    # skip empty or comment lines
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data:"):
                        data = line[len("data:"):].lstrip()
                        # Append space if previous chunk does not end with space
                        if partial_text and not partial_text.endswith(" "):
                            partial_text += " "
                        partial_text += data
                        yield partial_text

        except Exception as e:
            yield f"❌ Error sending message: {e}"

        # ----------------
        # Search Endpoint
        # ----------------


    async def send_message1(self, message: str, session_id: str, use_context: bool = True):
        """Send a chat message with streaming response from backend (SSE-aware)."""
        if not message or not session_id:
            yield "❌ Please provide both message and session ID"
            return

        url = "/chat/message/stream"  # relative to self.client.base_url
        payload = {
            "message": message,
            "chat_session_id": session_id,
            "use_context": use_context,
        }

        # Ensure Accept requests event-stream (helpful for servers that honour it)
        headers = self.get_headers().copy()
        headers["Accept"] = "text/event-stream"

        try:
            async with self.client.stream("POST", url, headers=headers, json=payload) as resp:
                # Helpful debug info if things go wrong
                content_type = resp.headers.get("content-type", "")
                if resp.status_code != 200:
                    body = await resp.aread()
                    try:
                        body_text = body.decode(errors="ignore")
                    except Exception:
                        body_text = str(body)
                    yield f"❌ Error: {resp.status_code} - {body_text}\n(content-type: {content_type})"
                    return

                partial_text = ""

                # SSE (text/event-stream) -> iterate lines and parse "data:" fields
                if "text/event-stream" in content_type:
                    async for line in resp.aiter_lines():
                        # skip empty/comment lines
                        if not line:
                            continue
                        if line.startswith(":"):  # SSE comment/ping
                            continue

                        # typical SSE data line: "data: {...}" or "data: chunk"
                        if line.startswith("data:"):
                            data = line[len("data:"):].lstrip()
                            # some streams use sentinel "[DONE]" — handle if present
                            if data == "[DONE]":
                                break
                            partial_text += data
                            yield partial_text
                        else:
                            # If server sends plain lines (no "data:"), append them anyway
                            partial_text += line
                            yield partial_text

                else:
                    # Fallback: plain chunked text
                    async for chunk in resp.aiter_text():
                        if not chunk.strip():
                            continue
                        partial_text += chunk
                        yield partial_text

                # final marker
                yield f"\n✅ Done."

        except Exception as e:
            # Print traceback to stdout/stderr (server logs) and surface concise message to UI
            traceback.print_exc()
            yield f"❌ Error sending message: {type(e).__name__}: {e}"



    async def search_knowledge_base(self, query: str, kb_id: str, top_k: int = 5) -> str:
        """Search the knowledge base."""
        try:
            if not query or not kb_id:
                return "❌ Please provide both query and knowledge base ID"

            resp = await self.client.post(
                "/search/",
                headers=self.get_headers(),
                json={"query": query, "knowledge_base_id": kb_id, "top_k": top_k},
            )

            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results") or []
                if not results:
                    return "No results found."

                lines = [f"🔍 Search Results for: '{query}'\n"]
                for i, res in enumerate(results, 1):
                    lines.append(f"{i}. Score: {res.get('score', 0.0):.3f}")
                    lines.append(f"   Document: {res.get('document_name')}")
                    lines.append(f"   Category: {res.get('data_source_category')}")
                    content = (res.get("content") or "")[:200]
                    lines.append(f"   Content: {content}...\n")

                lines.append(f"Total Results: {data.get('total_count', len(results))}")
                lines.append(f"Response Time: {data.get('response_time', 0.0):.2f}s")
                return "\n".join(lines)
            return f"❌ Error: {resp.status_code} - {resp.text}"
        except Exception as e:
            return f"❌ Error searching: {e}"


def create_gradio_app():
    """Create and configure the Gradio application."""
    ui = KnowledgeBaseUI()

    # Ensure client closes when process exits (best-effort)
    def _close_client_sync():
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Schedule close in running loop
                asyncio.create_task(ui.close())
            else:
                loop.run_until_complete(ui.close())
        except RuntimeError:
            # If no loop, create one temporarily
            asyncio.run(ui.close())

    atexit.register(_close_client_sync)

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
            elem_classes=["header"],
        )

        # Authentication section
        with gr.Row():
            token_input = gr.Textbox(
                label="🔐 API Token",
                value=DEFAULT_TOKEN,
                placeholder="Enter your API token",
                type="password",
            )

            def update_token(token):
                ui.token = token
                return "✅ Token updated"

            token_btn = gr.Button("Update Token")
            token_status = gr.Textbox(label="Status", interactive=False)
            token_btn.click(update_token, inputs=[token_input], outputs=[token_status])

        # Knowledge Base Management (Full CRUD)
        with gr.Tab("📚 Knowledge Bases"):
            with gr.Row():
                with gr.Column():
                    gr.Markdown("### Create")
                    kb_name = gr.Textbox(label="Name", placeholder="My Knowledge Base")
                    kb_desc = gr.Textbox(label="Description", placeholder="Description of the knowledge base")
                    create_kb_btn = gr.Button("Create Knowledge Base", variant="primary")
                    create_kb_output = gr.Textbox(label="Result", lines=5, interactive=False)

                with gr.Column():
                    gr.Markdown("### List")
                    list_kb_btn = gr.Button("List Knowledge Bases")
                    list_kb_output = gr.Textbox(label="Knowledge Bases", lines=12, interactive=False)

            create_kb_btn.click(ui.create_knowledge_base, inputs=[kb_name, kb_desc], outputs=[create_kb_output])
            list_kb_btn.click(ui.list_knowledge_bases, outputs=[list_kb_output])

            with gr.Row():
                with gr.Column():
                    gr.Markdown("### Get / Update / Delete")
                    get_kb_id = gr.Textbox(label="KB ID", placeholder="Enter KB ID")
                    get_kb_btn = gr.Button("Get KB")
                    get_kb_output = gr.Textbox(label="KB Details", lines=10, interactive=False)

                    # Update fields
                    upd_name = gr.Textbox(label="New Name (optional)")
                    upd_desc = gr.Textbox(label="New Description (optional)")
                    upd_active = gr.Checkbox(label="Active?", value=True)
                    update_kb_btn = gr.Button("Update KB")
                    update_kb_output = gr.Textbox(label="Update Result", lines=5, interactive=False)

                    # Delete
                    del_kb_btn = gr.Button("Delete KB", variant="stop")
                    del_kb_output = gr.Textbox(label="Delete Result", lines=3, interactive=False)

                # Wire up actions
                get_kb_btn.click(ui.get_knowledge_base, inputs=[get_kb_id], outputs=[get_kb_output])
                update_kb_btn.click(
                    ui.update_knowledge_base,
                    inputs=[get_kb_id, upd_name, upd_desc, upd_active],
                    outputs=[update_kb_output],
                )
                del_kb_btn.click(ui.delete_knowledge_base, inputs=[get_kb_id], outputs=[del_kb_output])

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
                ui.create_data_source,
                inputs=[ds_kb_id, ds_name, ds_category, ds_desc],
                outputs=[create_ds_output],
            )

        # Document Management
        with gr.Tab("📄 Documents"):
            with gr.Row():
                with gr.Column():
                    doc_file_path = gr.Textbox(label="File Path", placeholder="/path/to/document.pdf")
                    doc_ds_id = gr.Textbox(label="Data Source ID", placeholder="Enter Data Source ID")
                    upload_doc_btn = gr.Button("Upload Document", variant="primary")
                    upload_doc_output = gr.Textbox(label="Upload Result", lines=6, interactive=False)

                with gr.Column():
                    sync_doc_ids = gr.Textbox(label="Document IDs (comma-separated)", placeholder="doc1,doc2,doc3")
                    sync_kb_id = gr.Textbox(label="Knowledge Base ID", placeholder="Enter KB ID")
                    sync_doc_btn = gr.Button("Sync Documents", variant="secondary")
                    sync_doc_output = gr.Textbox(label="Sync Result", lines=10, interactive=False)

            upload_doc_btn.click(ui.upload_document, inputs=[doc_file_path, doc_ds_id], outputs=[upload_doc_output])
            sync_doc_btn.click(ui.sync_documents, inputs=[sync_doc_ids, sync_kb_id], outputs=[sync_doc_output])

        # Chat Interface
        with gr.Tab("💬 Chat"):
            with gr.Row():
                chat_kb_id = gr.Textbox(label="Knowledge Base ID", placeholder="Enter KB ID")
                chat_session_name = gr.Textbox(label="Session Name", placeholder="My Chat Session")
                create_chat_btn = gr.Button("Create Chat Session")
                create_chat_output = gr.Textbox(label="Result", lines=4, interactive=False)

            create_chat_btn.click(
                ui.create_chat_session,
                inputs=[chat_kb_id, chat_session_name],
                outputs=[create_chat_output],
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
                ui.send_message, inputs=[chat_message, chat_session_id, use_context], outputs=[chat_output]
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
                ui.search_knowledge_base,
                inputs=[search_query, search_kb_id, search_top_k],
                outputs=[search_output],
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
    # You can enable queue if you expect concurrent users
    # app.queue(concurrency_count=4, max_size=32)
    app.launch(server_name="0.0.0.0", server_port=7860, share=False, debug=True)
