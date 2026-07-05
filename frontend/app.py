import streamlit as st
import requests
import time
import uuid
API_URL = "http://localhost:8000"

st.set_page_config(page_title="Agentic RAG", layout="wide")
st.title("📚 Agentic RAG – Live Source & Pipeline Tracking")

# ---------- Sidebar ----------
with st.sidebar:
    st.header("Configuration")
    provider = st.radio("AI Provider", ("ollama", "mistral"), index=0)
    st.markdown("---")
    st.subheader("Upload Document")
    uploaded_file = st.file_uploader(
        "Choose a file (TXT, PDF, DOCX, PPTX, Image)",
        type=["txt", "pdf", "docx", "pptx", "png", "jpg", "jpeg"]
    )
    if uploaded_file is not None:
        if st.button("📤 Upload File"):
            with st.spinner("Uploading..."):
                try:
                    files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
                    resp = requests.post(f"{API_URL}/upload", files=files)
                    if resp.status_code == 200:
                        st.success(f"✅ {resp.json()['filename']} uploaded!")
                    else:
                        st.error(resp.json().get("detail", "Upload failed"))
                except Exception as e:
                    st.error(f"Error: {e}")
    st.markdown("---")
    force_full = st.checkbox("Force full re‑index (slow)", value=False)
    if st.button("🔄 Re‑index Documents"):
        with st.spinner("Ingesting..."):
            try:
                resp = requests.post(f"{API_URL}/ingest", json={"provider": provider, "force_full": force_full})
                st.success(f"Ingestion complete! ({resp.json()['status']})")
            except Exception as e:
                st.error(f"Ingestion failed: {e}")

# ---------- Session State for Chat ----------
if "messages" not in st.session_state:
    st.session_state.messages = []
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
# ---------- Display Chat History ----------
for i, msg in enumerate(st.session_state.messages):
    role = msg["role"]
    with st.chat_message(role):
        st.markdown(msg["content"])
        if role == "assistant" and "details" in msg:
            details = msg["details"]
            # Pipeline steps
            if "pipeline_steps" in details:
                with st.expander("⚙️ Pipeline Steps"):
                    for step in details["pipeline_steps"]:
                        st.write(step)
            # Source files
            if "sources" in details and details["sources"]:
                st.markdown("### 📂 Source Files Used")
                st.write(", ".join(sorted(details["sources"])))
            # Retrieved chunks
            if "doc_details" in details and details["doc_details"]:
                with st.expander("📄 Retrieved Document Chunks"):
                    for j, doc in enumerate(details["doc_details"], 1):
                        st.markdown(f"**{j}. {doc['source']}** (similarity: {doc['similarity']:.3f})")
                        if doc.get("heading"):
                            st.caption(f"Section: {doc['heading']}")
                        st.text(doc["content_preview"])
            # Tool call log
            if "tools_used" in details and details["tools_used"]:
                with st.expander("🔧 Full Tool Call Log"):
                    st.json(details["tools_used"])
            # If no tools and no sources
            if not details.get("used_search", True):
                st.info("ℹ️ Agent used general knowledge – no documents were searched.")

# ---------- Chat Input ----------
if prompt := st.chat_input("Ask a question about your documents..."):
    # Add user message to state and display
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Get response from API
    with st.spinner("Sbr jani wait ..."):
        try:
            resp = requests.post(
    f"{API_URL}/query",
    json={
        "question": prompt,
        "provider": provider,
        "session_id": st.session_state.session_id   # ← add this
    }
)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            st.error(f"Query failed: {e}")
            data = None

    if data:
        answer = data.get("answer", "No answer received.")
        tools_used = data.get("tools_used", [])
        iterations = data.get("iterations", 0)
        tool_summary = data.get("tool_summary", "")

        # Build pipeline steps
        pipeline_steps = [
            "1️⃣ Embedding query using " + ("Mistral" if provider == "mistral" else "Ollama (nomic-embed-text)"),
            "2️⃣ Searching ChromaDB for relevant documents",
            "3️⃣ Agent decision – use document context: " + (
                "Yes ✅" if any(t["tool"] == "search_documents" for t in tools_used) else "No ❌ (general knowledge)"
            ),
            "4️⃣ Generating final answer with " + ("Mistral" if provider == "mistral" else "Ollama (llama3.1:8b)")
        ]

        # Extract source files and chunk details
        sources = set()
        doc_details = []
        for tool in tools_used:
            if tool["tool"] == "search_documents" and tool.get("result", {}).get("success"):
                for doc in tool["result"]["results"]:
                    meta = doc.get("metadata", {})
                    source = meta.get("source", "Unknown file")
                    heading = meta.get("heading", "")
                    similarity = doc.get("similarity", 0)
                    sources.add(source)
                    doc_details.append({
                        "source": source,
                        "heading": heading,
                        "similarity": similarity,
                        "content_preview": doc["content"][:100] + "..."
                    })

        # Store assistant message with all details
        assistant_msg = {
            "role": "assistant",
            "content": answer,
            "details": {
                "pipeline_steps": pipeline_steps,
                "sources": sources,
                "doc_details": doc_details,
                "tools_used": tools_used,
                "used_search": any(t["tool"] == "search_documents" for t in tools_used),
            }
        }
        st.session_state.messages.append(assistant_msg)

        # Display the new assistant message
        with st.chat_message("assistant"):
            st.markdown(answer)
            # Show the same expandable details below the answer
            with st.expander("⚙️ Pipeline Steps"):
                for step in pipeline_steps:
                    st.write(step)
            if sources:
                st.markdown("### 📂 Source Files Used")
                st.write(", ".join(sorted(sources)))
            if doc_details:
                with st.expander("📄 Retrieved Document Chunks"):
                    for j, doc in enumerate(doc_details, 1):
                        st.markdown(f"**{j}. {doc['source']}** (similarity: {doc['similarity']:.3f})")
                        if doc.get("heading"):
                            st.caption(f"Section: {doc['heading']}")
                        st.text(doc["content_preview"])
            if tools_used:
                with st.expander("🔧 Full Tool Call Log"):
                    st.json(tools_used)
            if not sources and not any(t["tool"] == "search_documents" for t in tools_used):
                st.info("ℹ️ Agent used general knowledge – no documents were searched.")