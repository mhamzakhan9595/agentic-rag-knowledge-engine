import os
import json
import hashlib
import chromadb
from dotenv import load_dotenv
from .pdf_chunker import PDFChunker, ChunkingStrategy as PDFStrategy
from .word_chunker import WordChunker, ChunkingStrategy as WordStrategy
from .image_ocr import ocr_image
from providers import get_embedding

# Optional PPTX support
try:
    from .pptx_chunker import chunk_pptx
    PPTX_AVAILABLE = True
except ImportError:
    PPTX_AVAILABLE = False
    def chunk_pptx(*args, **kwargs):
        return []

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

VECTOR_DB_DIR = os.path.join(os.path.dirname(__file__), "..", "vector_data")
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
STATE_FILE = os.path.join(VECTOR_DB_DIR, "ingestion_state.json")

def file_hash(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            h.update(chunk)
    return h.hexdigest()

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)

def ingest(provider: str = "ollama", force_full: bool = False):
    client = chromadb.PersistentClient(path=VECTOR_DB_DIR)
    if force_full:
        try:
            client.delete_collection("documents")
            print("🗑️  Full re‑index: deleted existing collection.")
        except:
            pass
        state = {}
    else:
        state = load_state()
    try:
        collection = client.get_collection("documents")
    except:
        collection = client.create_collection("documents", metadata={"hnsw:space": "cosine"})
        state = {}
    new_state = {}
    skip_count = 0
    process_count = 0

    for filename in os.listdir(DATA_DIR):
        filepath = os.path.join(DATA_DIR, filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ('.txt', '.pdf', '.docx', '.pptx', '.png', '.jpg', '.jpeg'):
            continue
        current_hash = file_hash(filepath)
        stored = state.get(filename)
        if not force_full and stored and stored.get('hash') == current_hash:
            print(f"⏩ Skipping unchanged: {filename}")
            new_state[filename] = stored
            skip_count += 1
            continue
        if stored and 'chunk_ids' in stored:
            old_ids = stored['chunk_ids']
            try:
                collection.delete(ids=old_ids)
                print(f"🗑️  Removed {len(old_ids)} old chunks for {filename}")
            except Exception as e:
                print(f"⚠️  Could not remove old chunks: {e}")
        print(f"📄 Processing: {filename}")
        chunks_data = []
        if ext == '.txt':
            with open(filepath, 'r', encoding='utf-8') as f:
                text = f.read()
            words = text.split()
            for i in range(0, len(words), 200):
                chunk_text = ' '.join(words[i:i+200])
                if len(chunk_text.strip()) < 10:
                    continue
                cid = f"{filename}_{i//200}"
                chunks_data.append({
                    'text': chunk_text,
                    'metadata': {'source': filename, 'file_type': 'txt', 'chunk_index': i},
                    'id': cid
                })
        elif ext == '.pdf':
            chunker = PDFChunker(strategy=PDFStrategy.HYBRID, chunk_size=300, chunk_overlap=30)
            for c in chunker.chunk_pdf(filepath):
                chunks_data.append({
                    'text': c.text,
                    'metadata': c.metadata,
                    'id': f"{filename}_{c.chunk_id}"
                })
        elif ext == '.docx':
            chunker = WordChunker(strategy=WordStrategy.HYBRID, chunk_size=300, chunk_overlap=30)
            for c in chunker.chunk_docx(filepath):
                chunks_data.append({
                    'text': c.text,
                    'metadata': c.metadata,
                    'id': f"{filename}_{c.chunk_id}"
                })
        elif ext == '.pptx':
            if not PPTX_AVAILABLE:
                print("   ⚠️ PPTX support not available – skipping.")
                new_state[filename] = {'hash': current_hash, 'chunk_ids': []}  # skip processing
                continue
            chunks_data = chunk_pptx(filepath)
        elif ext in ('.png', '.jpg', '.jpeg'):
            with open(filepath, 'rb') as f:
                img_bytes = f.read()
            ocr_text = ocr_image(img_bytes)
            if ocr_text.strip():
                words = ocr_text.split()
                for i in range(0, len(words), 200):
                    chunk_text = ' '.join(words[i:i+200])
                    cid = f"{filename}_ocr_chunk_{i//200}"
                    chunks_data.append({
                        'text': chunk_text,
                        'metadata': {'source': filename, 'file_type': 'image', 'ocr': True},
                        'id': cid
                    })
        # Embed and insert in batches
        batch_size = 50
        new_ids = []
        for i in range(0, len(chunks_data), batch_size):
            batch = chunks_data[i:i+batch_size]
            texts = [b['text'] for b in batch]
            metadatas = [b['metadata'] for b in batch]
            ids = [b['id'] for b in batch]
            embeddings = [get_embedding(t, provider=provider) for t in texts]
            collection.add(embeddings=embeddings, documents=texts, metadatas=metadatas, ids=ids)
            new_ids.extend(ids)
            print(f"  ✅ Batch {i//batch_size+1}: {len(batch)} chunks")
        new_state[filename] = {'hash': current_hash, 'chunk_ids': new_ids}
        process_count += 1

    for fname in list(state.keys()):
        if not os.path.exists(os.path.join(DATA_DIR, fname)):
            old_ids = state[fname].get('chunk_ids', [])
            try:
                collection.delete(ids=old_ids)
                print(f"🗑️  Removed chunks for deleted file: {fname}")
            except:
                pass
            del state[fname]
    save_state(new_state)
    print(f"\n✅ Ingestion complete: {process_count} file(s) processed, {skip_count} file(s) unchanged, {sum(len(v['chunk_ids']) for v in new_state.values())} total chunks in DB.")

if __name__ == "__main__":
    import sys
    provider = sys.argv[1] if len(sys.argv) > 1 else "ollama"
    force = "--force-full" in sys.argv
    ingest(provider=provider, force_full=force)
