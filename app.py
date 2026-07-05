import os
import shutil
import uuid
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from agent import AIAgent
from ingestion.ingest import ingest as run_ingestion

load_dotenv()

DATA_DIR = os.path.join(os.path.dirname(__file__), "ingestion", "data")
os.makedirs(DATA_DIR, exist_ok=True)

# Updated to include all supported types
ALLOWED_EXTENSIONS = {".txt", ".pdf", ".docx", ".pptx", ".png", ".jpg", ".jpeg"}

app = FastAPI(title="Agentic RAG with Conversational Memory")

# ---------- NEW: session-based agent storage ----------
agents = {}   # session_id → AIAgent

class QueryRequest(BaseModel):
    question: str
    provider: str = "ollama"
    session_id: str = None   # None → auto-create new session

class QueryResponse(BaseModel):
    answer: str
    tools_used: list = []
    iterations: int = 0
    tool_summary: str = ""

class IngestRequest(BaseModel):
    provider: str = "ollama"
    force_full: bool = False

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {ALLOWED_EXTENSIONS}")
    safe_filename = os.path.basename(file.filename)
    file_path = os.path.join(DATA_DIR, safe_filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"status": "uploaded", "filename": safe_filename}

@app.post("/ingest")
async def ingest_endpoint(request: IngestRequest):
    run_ingestion(provider=request.provider, force_full=request.force_full)
    return {"status": "completed", "provider": request.provider}

# ---------- UPDATED /query endpoint with session memory ----------
@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    # Use existing session or create new one
    sid = request.session_id or str(uuid.uuid4())
    if sid not in agents:
        agents[sid] = AIAgent(provider=request.provider, vector_db_path="vector_data")
    
    result = agents[sid].run(request.question)
    return QueryResponse(
        answer=result["answer"],
        tools_used=result["tools_used"],
        iterations=result["iterations"],
        tool_summary=result["tool_summary"]
    )

# ---------- Optional: Reset a session ----------
@app.post("/reset")
async def reset(session_id: str = "default"):
    if session_id in agents:
        agents[session_id].reset()
        return {"status": "reset", "session_id": session_id}
    raise HTTPException(status_code=404, detail="Session not found")

@app.get("/health")
async def health():
    return {"status": "ok"}