"""Entrypoint to run the backend API.

Usage (from project root):
    python backend/main.py

Starts the FastAPI app exposed by the `backend` package on 127.0.0.1:8000.
"""
import sys
import os
import time
import subprocess
import uvicorn

# Add project root to path so `import backend` works whether run from root or from inside backend/
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
_env_file = os.path.join(PROJECT_ROOT, ".env")
if os.path.isfile(_env_file):
    load_dotenv(_env_file)
else:
    load_dotenv()


def ensure_port_free(port: int):
    """If a previous background or zombie process is holding the port on Windows,
    safely terminate it so Errno 10048 never blocks the user.
    """
    try:
        if os.name == "nt":
            current_pid = os.getpid()
            cmd = f'powershell -NoProfile -Command "$conn = Get-NetTCPConnection -LocalPort {port} -ErrorAction SilentlyContinue; if ($conn) {{ $p = $conn.OwningProcess | Select-Object -Unique; foreach ($procId in $p) {{ if ($procId -ne {current_pid}) {{ Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue }} }} }}"'
            subprocess.run(cmd, shell=True, capture_output=True)
            time.sleep(0.5)
    except Exception:
        pass


def main():
    port = int(os.getenv("PORT", os.getenv("BACKEND_PORT", "8000")))
    host = os.getenv("HOST", "0.0.0.0")
    reload = os.getenv("RELOAD", "false").lower() in ("true", "1", "yes")

    # Ensure port is not blocked by a zombie process from a previous run
    ensure_port_free(port)

    print(f"Starting Therapy Notes Summarizer server on http://{host}:{port} (reload={reload})")
    uvicorn.run("backend:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    main()
