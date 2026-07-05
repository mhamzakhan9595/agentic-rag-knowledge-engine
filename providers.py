"""
Multi‑provider support: Ollama (local) and Mistral (cloud)
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")

def get_embedding(text: str, provider: str = "ollama", model: str = None) -> list:
    if provider == "mistral":
        if not MISTRAL_API_KEY:
            raise ValueError("MISTRAL_API_KEY not set")
        m = model or os.getenv("MISTRAL_EMBEDDING_MODEL", "mistral-embed")
        resp = requests.post(
            "https://api.mistral.ai/v1/embeddings",
            headers={"Authorization": f"Bearer {MISTRAL_API_KEY}", "Content-Type": "application/json"},
            json={"model": m, "input": [text]}
        )
        resp.raise_for_status()
        return resp.json()["data"][0]["embedding"]
    else:  # ollama
        m = model or os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
        resp = requests.post(
            f"{OLLAMA_BASE_URL}/api/embeddings",
            json={"model": m, "prompt": text}
        )
        resp.raise_for_status()
        return resp.json()["embedding"]

def generate_text(prompt: str, provider: str = "ollama", model: str = None) -> str:
    if provider == "mistral":
        if not MISTRAL_API_KEY:
            raise ValueError("MISTRAL_API_KEY not set")
        m = model or os.getenv("MISTRAL_LLM_MODEL", "mistral-large-latest")
        resp = requests.post(
            "https://api.mistral.ai/v1/chat/completions",
            headers={"Authorization": f"Bearer {MISTRAL_API_KEY}", "Content-Type": "application/json"},
            json={
                "model": m,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1
            }
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
    else:  # ollama
        m = model or os.getenv("LLM_MODEL", "llama3.1:8b")
        resp = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={"model": m, "prompt": prompt, "stream": False}
        )
        resp.raise_for_status()
        return resp.json()["response"].strip()
