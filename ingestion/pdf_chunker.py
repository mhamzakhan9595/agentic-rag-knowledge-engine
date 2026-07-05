"""
SMART PDF CHUNKING – guaranteed pdfplumber
"""

import os
import re
import hashlib
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

import pdfplumber   # guaranteed available
PDFPLUMBER_AVAILABLE = True

try:
    import pypdf
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False

# Optional OCR
try:
    from .image_ocr import ocr_pdf_page
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False
    def ocr_pdf_page(*args, **kwargs):
        return ""


class ChunkingStrategy(Enum):
    FIXED_SIZE = "fixed_size"
    PAGE_BASED = "page_based"
    HEADING_BASED = "heading_based"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


@dataclass
class PDFMetadata:
    filename: str
    total_pages: int = 0
    title: Optional[str] = None
    author: Optional[str] = None
    creation_date: Optional[str] = None
    subject: Optional[str] = None
    has_tables: bool = False
    has_ocr: bool = False


@dataclass
class Chunk:
    text: str
    metadata: Dict[str, Any]
    chunk_id: str
    page_range: Tuple[int, int] = (0,0)
    strategy_used: str = ""


class PDFChunker:
    def __init__(self, strategy=ChunkingStrategy.HYBRID, chunk_size=300, chunk_overlap=30,
                 min_chunk_size=20, preserve_tables=True, extract_metadata=True,
                 detect_headings=True):
        self.strategy = strategy
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.preserve_tables = preserve_tables
        self.extract_metadata = extract_metadata
        self.detect_headings = detect_headings

    def extract_text_from_pdf(self, filepath: str) -> Tuple[str, PDFMetadata]:
        metadata = PDFMetadata(filename=os.path.basename(filepath))
        text = ""

        # Primary: pdfplumber (always available)
        try:
            with pdfplumber.open(filepath) as pdf:
                metadata.total_pages = len(pdf.pages)
                if pdf.metadata:
                    metadata.title = pdf.metadata.get('Title', None)
                    metadata.author = pdf.metadata.get('Author', None)
                    metadata.subject = pdf.metadata.get('Subject', None)

                for i, page in enumerate(pdf.pages):
                    page_text = page.extract_text() or ""
                    # OCR fallback for scanned pages
                    if len(page_text.strip()) < 50 and OCR_AVAILABLE:
                        ocr_text = ocr_pdf_page(filepath, i)
                        if ocr_text.strip():
                            page_text = ocr_text
                            metadata.has_ocr = True
                    # Tables
                    if self.preserve_tables:
                        tables = page.extract_tables()
                        if tables:
                            metadata.has_tables = True
                            for table in tables:
                                table_text = self._table_to_text(table)
                                page_text += f"\n[TABLE]\n{table_text}\n[/TABLE]\n"
                    text += f"\n[PAGE_{i+1}]\n{page_text}\n[/PAGE_{i+1}]\n"
                return text, metadata
        except Exception as e:
            print(f"pdfplumber error: {e}, falling back to pypdf...")

        # Fallback: pypdf
        if PYPDF_AVAILABLE:
            try:
                reader = pypdf.PdfReader(filepath)
                metadata.total_pages = len(reader.pages)
                if reader.metadata:
                    metadata.title = reader.metadata.get('/Title', None)
                    metadata.author = reader.metadata.get('/Author', None)
                    metadata.subject = reader.metadata.get('/Subject', None)
                for i, page in enumerate(reader.pages):
                    page_text = page.extract_text() or ""
                    if len(page_text.strip()) < 50 and OCR_AVAILABLE:
                        ocr_text = ocr_pdf_page(filepath, i)
                        if ocr_text.strip():
                            page_text = ocr_text
                    text += f"\n[PAGE_{i+1}]\n{page_text}\n[/PAGE_{i+1}]\n"
                return text, metadata
            except Exception as e:
                print(f"pypdf error: {e}")

        return text, metadata

    def _table_to_text(self, table):
        rows = []
        for row in table:
            rows.append(" | ".join([str(cell) if cell else "" for cell in row]))
        return "\n".join(rows)

    def _clean_text(self, text: str) -> str:
        text = re.sub(r'\n\s*\n', '\n\n', text)
        text = re.sub(r'[ \t]+', ' ', text)
        text = re.sub(r'\[PAGE_\d+\]|\[/PAGE_\d+\]', '', text)
        return text.strip()

    def chunk_by_fixed_size(self, text: str, metadata: Dict) -> List[Chunk]:
        words = text.split()
        chunks = []
        for i in range(0, len(words), self.chunk_size - self.chunk_overlap):
            chunk_text = ' '.join(words[i:i+self.chunk_size])
            if len(chunk_text.split()) < self.min_chunk_size:
                continue
            chunks.append(Chunk(text=chunk_text, metadata=metadata,
                                chunk_id=hashlib.md5(chunk_text.encode()).hexdigest()[:12],
                                strategy_used='fixed_size'))
        return chunks

    def chunk_semantic(self, text: str, metadata: Dict) -> List[Chunk]:
        paragraphs = text.split('\n\n')
        chunks = []
        current = []
        cur_len = 0
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            wc = len(para.split())
            if cur_len + wc > self.chunk_size and current:
                chunk_text = ' '.join(current)
                chunks.append(Chunk(text=chunk_text, metadata=metadata,
                                    chunk_id=hashlib.md5(chunk_text.encode()).hexdigest()[:12],
                                    strategy_used='semantic'))
                current = []
                cur_len = 0
            current.append(para)
            cur_len += wc
        if current:
            chunk_text = ' '.join(current)
            if len(chunk_text.split()) >= self.min_chunk_size:
                chunks.append(Chunk(text=chunk_text, metadata=metadata,
                                    chunk_id=hashlib.md5(chunk_text.encode()).hexdigest()[:12],
                                    strategy_used='semantic'))
        return chunks if chunks else self.chunk_by_fixed_size(text, metadata)

    def chunk_pdf(self, filepath: str) -> List[Chunk]:
        print(f"\n📄 Processing PDF: {os.path.basename(filepath)}")
        text, pdf_metadata = self.extract_text_from_pdf(filepath)
        text = self._clean_text(text)
        print(f"   Pages: {pdf_metadata.total_pages}")
        print(f"   Words: {len(text.split())}")
        if not text.strip():
            print("   ⚠️ No text extracted – PDF may be scanned or empty.")
            return []
        base_metadata = {
            'source': pdf_metadata.filename,
            'file_type': 'pdf',
            'total_pages': pdf_metadata.total_pages,
            'title': pdf_metadata.title or 'Untitled',
            'author': pdf_metadata.author or 'Unknown',
            'has_ocr': pdf_metadata.has_ocr
        }
        if self.strategy == ChunkingStrategy.SEMANTIC:
            chunks = self.chunk_semantic(text, base_metadata)
        else:
            chunks = self.chunk_by_fixed_size(text, base_metadata)
        print(f"   Created {len(chunks)} chunks")
        return chunks
