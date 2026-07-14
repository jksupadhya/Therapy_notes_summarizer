"""Entrypoint to run the backend API.

Usage (from project root):
    python backend/main.py

Starts the FastAPI app exposed by the `backend` package on 127.0.0.1:8000.
"""
import sys
import os
import uvicorn

# Add project root to path so `import backend` works when run as a script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    port = int(os.getenv("BACKEND_PORT", "8000"))
    uvicorn.run("backend:app", host="127.0.0.1", port=port, reload=True)


if __name__ == "__main__":
    main()
