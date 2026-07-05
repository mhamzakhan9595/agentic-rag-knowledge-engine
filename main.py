import sys
import os

def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py ingest [ollama|mistral] [--force-full]  OR  python main.py serve")
        return

    cmd = sys.argv[1].lower()

    if cmd == "ingest":
        # Determine provider and force flag
        provider = "ollama"
        force_full = "--force-full" in sys.argv
        for arg in sys.argv[2:]:
            if arg in ("ollama", "mistral"):
                provider = arg

        # Call ingestion directly (same process, same venv)
        from ingestion.ingest import ingest
        ingest(provider=provider, force_full=force_full)

    elif cmd == "serve":
        import subprocess
        subprocess.run(["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--reload"])
    else:
        print(f"Unknown command: {cmd}")

if __name__ == "__main__":
    main()
