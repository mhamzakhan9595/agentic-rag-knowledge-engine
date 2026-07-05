import os
import hashlib

def chunk_pptx(filepath: str, chunk_size: int = 300) -> list:
    """Extract text from PowerPoint slides and chunk by slide groups."""
    try:
        from pptx import Presentation
    except ImportError:
        print("⚠️ python-pptx not installed – skipping PPTX file.")
        return []
    
    prs = Presentation(filepath)
    slides_text = []
    for slide_num, slide in enumerate(prs.slides, 1):
        slide_text = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                slide_text.append(shape.text_frame.text)
            if shape.has_table:
                table = shape.table
                rows = []
                for row in table.rows:
                    cells = [cell.text for cell in row.cells]
                    rows.append(" | ".join(cells))
                slide_text.append("\n".join(rows))
        text = "\n".join(slide_text).strip()
        if text:
            slides_text.append((slide_num, text))

    chunks = []
    current_slides = []
    current_words = 0
    current_text_parts = []
    for slide_num, text in slides_text:
        wc = len(text.split())
        if current_words + wc > chunk_size and current_slides:
            chunk_text = "\n\n".join(current_text_parts)
            chunk_id = hashlib.md5(chunk_text.encode()).hexdigest()[:12]
            chunks.append({
                'text': chunk_text,
                'metadata': {
                    'source': os.path.basename(filepath),
                    'file_type': 'pptx',
                    'slides': [s for s,_ in current_slides],
                    'strategy': 'slide_grouped'
                },
                'id': f"{os.path.basename(filepath)}_{chunk_id}"
            })
            current_slides = []
            current_text_parts = []
            current_words = 0
        current_slides.append((slide_num, text))
        current_text_parts.append(f"[Slide {slide_num}]\n{text}")
        current_words += wc
    if current_slides:
        chunk_text = "\n\n".join(current_text_parts)
        chunk_id = hashlib.md5(chunk_text.encode()).hexdigest()[:12]
        chunks.append({
            'text': chunk_text,
            'metadata': {
                'source': os.path.basename(filepath),
                'file_type': 'pptx',
                'slides': [s for s,_ in current_slides],
                'strategy': 'slide_grouped'
            },
            'id': f"{os.path.basename(filepath)}_{chunk_id}"
        })
    return chunks
