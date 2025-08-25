"""
Text processing utilities for document parsing and chunking.
"""

import hashlib
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
import tiktoken
from loguru import logger

# Document processing imports
import PyPDF2
from docx import Document
import markdown

from app.core.config import settings


class TextProcessor:
    """
    Service for processing and chunking text from various document formats.
    """
    
    def __init__(self):
        self.tokenizer = tiktoken.get_encoding("cl100k_base")  # GPT-4 tokenizer
        self.chunk_size = settings.CHUNK_SIZE
        self.chunk_overlap = settings.CHUNK_OVERLAP
    
    async def process_file(self, file_path: str, file_type: str) -> Dict[str, Any]:
        """
        Process a file and extract text content.
        
        Args:
            file_path: Path to the file
            file_type: Type of file (pdf, txt, md, docx)
            
        Returns:
            Dict[str, Any]: Processed content with metadata
        """
        try:
            file_path_obj = Path(file_path)
            
            if not file_path_obj.exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            
            # Extract text based on file type
            if file_type.lower() == "pdf":
                content = await self._extract_pdf_text(file_path)
            elif file_type.lower() == "txt":
                content = await self._extract_txt_text(file_path)
            elif file_type.lower() == "md":
                content = await self._extract_md_text(file_path)
            elif file_type.lower() == "docx":
                content = await self._extract_docx_text(file_path)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")
            
            # Clean and normalize text
            cleaned_content = self._clean_text(content)
            
            # Calculate metadata
            char_count = len(cleaned_content)
            token_count = len(self.tokenizer.encode(cleaned_content))
            word_count = len(cleaned_content.split())
            
            # Generate content hash
            content_hash = hashlib.sha256(cleaned_content.encode()).hexdigest()
            
            return {
                "content": cleaned_content,
                "metadata": {
                    "file_type": file_type,
                    "char_count": char_count,
                    "word_count": word_count,
                    "token_count": token_count,
                    "content_hash": content_hash
                }
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to process file {file_path}: {e}")
            raise
    
    async def _extract_pdf_text(self, file_path: str) -> str:
        """Extract text from PDF file."""
        try:
            with open(file_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                text = ""
                
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
                
                return text
                
        except Exception as e:
            logger.error(f"❌ Failed to extract PDF text: {e}")
            raise
    
    async def _extract_txt_text(self, file_path: str) -> str:
        """Extract text from TXT file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                return file.read()
                
        except UnicodeDecodeError:
            # Try with different encoding
            with open(file_path, 'r', encoding='latin-1') as file:
                return file.read()
    
    async def _extract_md_text(self, file_path: str) -> str:
        """Extract text from Markdown file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                md_content = file.read()
                
            # Convert markdown to plain text
            html = markdown.markdown(md_content)
            
            # Remove HTML tags
            clean_text = re.sub('<[^<]+?>', '', html)
            
            return clean_text
            
        except Exception as e:
            logger.error(f"❌ Failed to extract Markdown text: {e}")
            raise
    
    async def _extract_docx_text(self, file_path: str) -> str:
        """Extract text from DOCX file."""
        try:
            doc = Document(file_path)
            text = ""
            
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        text += cell.text + " "
                    text += "\n"
            
            return text
            
        except Exception as e:
            logger.error(f"❌ Failed to extract DOCX text: {e}")
            raise
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text content."""
        if not text:
            return ""
        
        # Remove excessive whitespace
        text = re.sub(r'\n\s*\n', '\n\n', text)  # Multiple newlines to double newline
        text = re.sub(r'[ \t]+', ' ', text)      # Multiple spaces/tabs to single space
        
        # Remove special characters that might interfere with processing
        text = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', text)
        
        # Strip leading/trailing whitespace
        text = text.strip()
        
        return text
    
    def chunk_text(self, text: str, metadata: Optional[Dict] = None) -> List[Dict[str, Any]]:
        """
        Split text into chunks for vector storage.
        
        Args:
            text: Text to chunk
            metadata: Optional metadata to include with each chunk
            
        Returns:
            List[Dict[str, Any]]: List of text chunks with metadata
        """
        if not text:
            return []
        
        chunks = []
        
        # Split text into sentences first
        sentences = self._split_into_sentences(text)
        
        current_chunk = ""
        current_tokens = 0
        
        for sentence in sentences:
            sentence_tokens = len(self.tokenizer.encode(sentence))
            
            # If adding this sentence would exceed chunk size, save current chunk
            if current_tokens + sentence_tokens > self.chunk_size and current_chunk:
                chunks.append(self._create_chunk(current_chunk, len(chunks), metadata))
                
                # Start new chunk with overlap
                overlap_text = self._get_overlap_text(current_chunk)
                current_chunk = overlap_text + sentence
                current_tokens = len(self.tokenizer.encode(current_chunk))
            else:
                current_chunk += (" " if current_chunk else "") + sentence
                current_tokens += sentence_tokens
        
        # Add the last chunk if there's remaining text
        if current_chunk.strip():
            chunks.append(self._create_chunk(current_chunk, len(chunks), metadata))
        
        logger.info(f"✅ Created {len(chunks)} chunks from text")
        return chunks
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Simple sentence splitting - can be enhanced with nltk or spacy
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _get_overlap_text(self, text: str) -> str:
        """Get overlap text for chunk continuity."""
        tokens = self.tokenizer.encode(text)
        
        if len(tokens) <= self.chunk_overlap:
            return text
        
        # Take last chunk_overlap tokens
        overlap_tokens = tokens[-self.chunk_overlap:]
        return self.tokenizer.decode(overlap_tokens)
    
    def _create_chunk(self, content: str, index: int, metadata: Optional[Dict] = None) -> Dict[str, Any]:
        """Create a chunk dictionary with content and metadata."""
        chunk_metadata = {
            "chunk_index": index,
            "char_count": len(content),
            "token_count": len(self.tokenizer.encode(content)),
            "word_count": len(content.split())
        }
        
        if metadata:
            chunk_metadata.update(metadata)
        
        return {
            "content": content.strip(),
            "metadata": chunk_metadata
        }
    
    def calculate_tokens(self, text: str) -> int:
        """Calculate token count for text."""
        return len(self.tokenizer.encode(text))
    
    def truncate_to_tokens(self, text: str, max_tokens: int) -> str:
        """Truncate text to maximum token count."""
        tokens = self.tokenizer.encode(text)
        
        if len(tokens) <= max_tokens:
            return text
        
        truncated_tokens = tokens[:max_tokens]
        return self.tokenizer.decode(truncated_tokens)
    
    def extract_keywords(self, text: str, max_keywords: int = 10) -> List[str]:
        """Extract keywords from text (simple implementation)."""
        # Remove common stop words and extract significant terms
        stop_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
            'should', 'may', 'might', 'must', 'can', 'this', 'that', 'these', 'those'
        }
        
        # Extract words
        words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
        
        # Filter stop words and count frequency
        word_freq = {}
        for word in words:
            if word not in stop_words:
                word_freq[word] = word_freq.get(word, 0) + 1
        
        # Sort by frequency and return top keywords
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        return [word for word, freq in sorted_words[:max_keywords]]


# Global text processor instance
text_processor = TextProcessor()