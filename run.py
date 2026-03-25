"""Launch the Air-Quality API, CosmosDB API, and Streamlit frontend together."""

import subprocess
import sys
import os


ROOT = os.path.dirname(__file__)

SERVERS = [
    {
        "name": "Azure Air-Quality API",
        "cwd": os.path.join(ROOT, "api"),
        "cmd": [sys.executable, "-m", "uvicorn", "main:app", "--port", "8000", "--reload"],
    },
    {
        "name": "CosmosDB API",
        "cwd": os.path.join(ROOT, "cosmosDB"),
        "cmd": [sys.executable, "-m", "uvicorn", "app:app", "--port", "8001", "--reload"],
    },
    {
        "name": "Streamlit Frontend",
        "cwd": os.path.join(ROOT, "frontend-UI"),
        "cmd": [sys.executable, "-m", "streamlit", "run", "airaware_ui.py", "--server.port", "8501"],
    },
]


def main():
    processes: list[subprocess.Popen] = []

    for server in SERVERS:
        print(f"Starting {server['name']}...")
        proc = subprocess.Popen(server["cmd"], cwd=server["cwd"])
        processes.append(proc)

    print("\nAll services running:")
    print("  Streamlit Frontend     -> http://localhost:8501")
    print("  Azure Air-Quality API  -> http://localhost:8000")
    print("  CosmosDB API           -> http://localhost:8001")
    print("  Game                   -> http://localhost:8000/game")
    print("\nPress Ctrl+C to stop all.\n")

    try:
        for proc in processes:
            proc.wait()
    except KeyboardInterrupt:
        print("\nShutting down...")
        for proc in processes:
            proc.terminate()
        for proc in processes:
            proc.wait()


if __name__ == "__main__":
    main()
