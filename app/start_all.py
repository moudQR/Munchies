import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

# running `python app/start_all.py` doesn't put src/ on sys.path; do it manually
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psychef.config import ROOT, load_config

# one command for the demo machine: both MCP servers, then the app; Ctrl+C stops all three


def port_open(url):
    parsed = urlparse(url)
    try:
        with socket.create_connection((parsed.hostname, parsed.port), timeout=0.3):
            return True
    except OSError:
        return False


def main():
    settings = load_config()
    servers = {
        "kitchen-lab": (settings["mcp"]["kitchen_lab_url"], ROOT / "mcp_servers" / "kitchen_lab.py"),
        "pantry": (settings["mcp"]["pantry_url"], ROOT / "mcp_servers" / "pantry.py"),
    }
    if not port_open(settings["runtime"]["ollama_url"]):
        sys.exit(f"Ollama isn't answering on {settings['runtime']['ollama_url']}: start it first (ollama serve).")
    started = []
    try:
        for name, (url, script) in servers.items():
            if port_open(url):
                print(f"{name} already running on {url}")
                continue
            started.append(subprocess.Popen([sys.executable, str(script)], cwd=ROOT))
            deadline = time.time() + 30
            while not port_open(url):
                if time.time() > deadline or started[-1].poll() is not None:
                    sys.exit(f"{name} didn't start on {url}; run {script.name} by hand to see the error.")
                time.sleep(0.5)
            print(f"{name} ready on {url}")
        subprocess.run([sys.executable, str(ROOT / "app" / "gradio_app.py")], cwd=ROOT)
    except KeyboardInterrupt:
        pass
    finally:
        for process in started:
            process.terminate()


if __name__ == "__main__":
    main()
