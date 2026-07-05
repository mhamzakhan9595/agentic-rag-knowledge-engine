"""
SMART WORD (DOCX) CHUNKING STRATEGIES
Leverages heading styles, lists, and tables for structured chunking
"""

import os
import re
import hashlib
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

try:
    from docx import Document
    from docx.oxml.ns import qn
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False


class ChunkingStrategy(Enum):
    """Available chunking strategies for Word documents"""
    FIXED_SIZE = "fixed_size"
    HEADING_BASED = "heading_based"   # Uses built-in heading styles
    SEMANTIC = "semantic"            # Splits on paragraph boundaries
    HYBRID = "hybrid"                # Heading first, then semantic, then fixed


@dataclass
class WordMetadata:
    """Extracted Word document metadata"""
    filename: str
    title: Optional[str] = None
    author: Optional[str] = None
    created: Optional[str] = None
    modified: Optional[str] = None
    paragraphs_count: int = 0
    headings_count: int = 0
    has_tables: bool = False


@dataclass
class Chunk:
    """A single document chunk"""
    text: str
    metadata: Dict[str, Any]
    chunk_id: str
    strategy_used: str


class WordChunker:
    """
    Smart DOCX Chunker that understands heading styles
    """
    
    def __init__(
        self,
        strategy: ChunkingStrategy = ChunkingStrategy.HYBRID,
        chunk_size: int = 500,           # Words per chunk (for fixed size)
        chunk_overlap: int = 50,         # Overlap between chunks
        min_chunk_size: int = 20,        # Minimum words per chunk
        preserve_tables: bool = True,
        extract_metadata: bool = True
    ):
        self.strategy = strategy
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.preserve_tables = preserve_tables
        self.extract_metadata = extract_metadata
        
        # Heading style mapping (Word internal names)
        self.heading_styles = {
            'Heading 1': 1,
            'Heading 2': 2,
            'Heading 3': 3,
            'Heading 4': 4,
            'heading 1': 1,
            'heading 2': 2,
            'heading 3': 3,
            'heading 4': 4,
            'Title': 1,
        }
    
    def extract_content_from_docx(self, filepath: str) -> Tuple[List[Dict], WordMetadata]:
        """
        Extract structured content from DOCX.
        Returns a list of elements: paragraphs with styles, and tables.
        """
        if not DOCX_AVAILABLE:
            raise ImportError("python-docx is required. Install with: pip install python-docx")
        
        doc = Document(filepath)
        elements = []
        metadata = WordMetadata(
            filename=os.path.basename(filepath),
            paragraphs_count=len(doc.paragraphs)
        )
        
        # Extract core properties if available
        core_props = doc.core_properties
        metadata.title = core_props.title or None
        metadata.author = core_props.author or None
        metadata.created = str(core_props.created) if core_props.created else None
        metadata.modified = str(core_props.modified) if core_props.modified else None
        
        # Count headings
        heading_count = 0
        for para in doc.paragraphs:
            if para.style.name in self.heading_styles:
                heading_count += 1
        metadata.headings_count = heading_count
        
        # Process all paragraphs and tables in document order
        # The body contains paragraphs and tables interspersed
        body = doc.element.body
        para_index = 0
        table_index = 0
        
        for child in body:
            if child.tag == qn('w:p'):  # Paragraph
                if para_index < len(doc.paragraphs):
                    para = doc.paragraphs[para_index]
                    para_index += 1
                    text = para.text.strip()
                    if not text:
                        continue
                    
                    style_name = para.style.name if para.style else ''
                    heading_level = self.heading_styles.get(style_name, None)
                    
                    elements.append({
                        'type': 'paragraph',
                        'text': text,
                        'style': style_name,
                        'heading_level': heading_level,
                        'is_heading': heading_level is not None,
                    })
            
            elif child.tag == qn('w:tbl'):  # Table
                if table_index < len(doc.tables):
                    table = doc.tables[table_index]
                    table_index += 1
                    if self.preserve_tables:
                        metadata.has_tables = True
                        table_text = self._table_to_text(table)
                        elements.append({
                            'type': 'table',
                            'text': table_text,
                            'style': 'Table',
                            'heading_level': None,
                            'is_heading': False,
                        })
        
        return elements, metadata
    
    def _table_to_text(self, table) -> str:
        """Convert a docx table to readable text"""
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(" | ".join(cells))
        return "\n".join(rows)
    
    def chunk_by_headings(self, elements: List[Dict], metadata: Dict) -> List[Chunk]:
        """
        Chunk by heading styles.
        Each heading starts a new chunk, including all content until the next heading of same or higher level.
        """
        chunks = []
        current_heading = None
        current_content = []
        
        for elem in elements:
            if elem.get('is_heading'):
                # Save previous chunk
                if current_content:
                    chunk_text = "\n".join(current_content)
                    if len(chunk_text.split()) >= self.min_chunk_size:
                        chunks.append(self._create_chunk(
                            chunk_text,
                            {**metadata, 'heading': current_heading or 'Untitled'},
                            'heading_based'
                        ))
                    current_content = []
                
                current_heading = elem['text']
                current_content.append(elem['text'])  # Include heading in chunk
            else:
                current_content.append(elem['text'])
        
        # Last chunk
        if current_content:
            chunk_text = "\n".join(current_content)
            if len(chunk_text.split()) >= self.min_chunk_size:
                chunks.append(self._create_chunk(
                    chunk_text,
                    {**metadata, 'heading': current_heading or 'Untitled'},
                    'heading_based'
                ))
        
        return chunks if chunks else self.chunk_by_fixed_size(elements, metadata)
    
    def chunk_by_fixed_size(self, elements: List[Dict], metadata: Dict) -> List[Chunk]:
        """Combine all text and chunk by word count."""
        all_text = "\n".join([e['text'] for e in elements])
        words = all_text.split()
        
        chunks = []
        for i in range(0, len(words), self.chunk_size - self.chunk_overlap):
            chunk_words = words[i:i + self.chunk_size]
            chunk_text = " ".join(chunk_words)
            if len(chunk_words) < self.min_chunk_size:
                continue
            chunks.append(self._create_chunk(
                chunk_text,
                {**metadata, 'chunk_index': i},
                'fixed_size'
            ))
        return chunks
    
    def chunk_semantic(self, elements: List[Dict], metadata: Dict) -> List[Chunk]:
        """
        Semantic chunking: groups consecutive paragraphs (and tables) into chunks,
        trying to keep natural breaks.
        """
        chunks = []
        current_chunk = []
        current_size = 0
        
        for elem in elements:
            text = elem['text']
            para_words = len(text.split())
            
            # Start new chunk if adding would exceed limit and we already have content
            if current_size + para_words > self.chunk_size and current_chunk:
                chunk_text = "\n".join(current_chunk)
                chunks.append(self._create_chunk(
                    chunk_text,
                    {**metadata, 'paragraph_count': len(current_chunk)},
                    'semantic'
                ))
                current_chunk = []
                current_size = 0
            
            current_chunk.append(text)
            current_size += para_words
        
        if current_chunk:
            chunk_text = "\n".join(current_chunk)
            if len(chunk_text.split()) >= self.min_chunk_size:
                chunks.append(self._create_chunk(
                    chunk_text,
                    {**metadata, 'paragraph_count': len(current_chunk)},
                    'semantic'
                ))
        
        return chunks if chunks else self.chunk_by_fixed_size(elements, metadata)
    
    def chunk_hybrid(self, elements: List[Dict], metadata: Dict) -> List[Chunk]:
        """Try heading-based first; if few headings, fallback to semantic; then fixed."""
        heading_chunks = self.chunk_by_headings(elements, metadata)
        # If we got meaningful sections (>1 chunk), use them
        if len(heading_chunks) > 1:
            return heading_chunks
        
        semantic_chunks = self.chunk_semantic(elements, metadata)
        if len(semantic_chunks) > 1:
            return semantic_chunks
        
        return self.chunk_by_fixed_size(elements, metadata)
    
    def _create_chunk(self, text: str, metadata: Dict, strategy: str) -> Chunk:
        chunk_id = hashlib.md5(text.encode()).hexdigest()[:12]
        return Chunk(
            text=text,
            metadata=metadata,
            chunk_id=chunk_id,
            strategy_used=strategy
        )
    
    def chunk_docx(self, filepath: str) -> List[Chunk]:
        """Main entry point: extract and chunk a Word file."""
        print(f"\n📄 Processing DOCX: {os.path.basename(filepath)}")
        elements, word_meta = self.extract_content_from_docx(filepath)
        
        # Build metadata dict for each chunk
        base_metadata = {
            'source': word_meta.filename,
            'file_type': 'docx',
            'title': word_meta.title or 'Untitled',
            'author': word_meta.author or 'Unknown',
            'headings_count': word_meta.headings_count,
            'has_tables': word_meta.has_tables,
            'paragraphs': word_meta.paragraphs_count,
        }
        
        print(f"   Headings found: {word_meta.headings_count}")
        print(f"   Paragraphs: {word_meta.paragraphs_count}")
        print(f"   Tables: {'Yes' if word_meta.has_tables else 'No'}")
        print(f"   Strategy: {self.strategy.value}")
        
        # Choose chunking method
        if self.strategy == ChunkingStrategy.HEADING_BASED:
            chunks = self.chunk_by_headings(elements, base_metadata)
        elif self.strategy == ChunkingStrategy.SEMANTIC:
            chunks = self.chunk_semantic(elements, base_metadata)
        elif self.strategy == ChunkingStrategy.FIXED_SIZE:
            chunks = self.chunk_by_fixed_size(elements, base_metadata)
        else:  # HYBRID
            chunks = self.chunk_hybrid(elements, base_metadata)
        
        print(f"   Created {len(chunks)} chunks")
        for i, chunk in enumerate(chunks):
            print(f"   Chunk {i}: {len(chunk.text.split())} words | Strategy: {chunk.strategy_used} | Heading: {chunk.metadata.get('heading', 'N/A')}")
        
        return chunks


# Demo function to test strategies on a DOCX
def demo_word_chunking(filepath: str):
    strategies = [
        ChunkingStrategy.FIXED_SIZE,
        ChunkingStrategy.HEADING_BASED,
        ChunkingStrategy.SEMANTIC,
        ChunkingStrategy.HYBRID
    ]
    
    for strategy in strategies:
        print(f"\n{'='*60}")
        print(f"STRATEGY: {strategy.value}")
        print(f"{'='*60}")
        chunker = WordChunker(strategy=strategy, chunk_size=300)
        chunks = chunker.chunk_docx(filepath)
        print(f"\n📊 Results: {len(chunks)} chunks, avg words: {sum(len(c.text.split()) for c in chunks)/max(len(chunks),1):.0f}")
        if chunks:
            print(f"   Preview: {chunks[0].text[:200]}...")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
        demo_word_chunking(filepath)
    else:
        print("Usage: python word_chunker.py <docx_filepath>")
