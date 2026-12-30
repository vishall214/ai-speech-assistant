"""Run from the repository root using the project's Python environment."""
import os, sys, subprocess, time, webbrowser, json, urllib.request, socket
from contextlib import ExitStack
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
sys.path.insert(0, str(root / 'ai-layer'))
import settings

def run(*args):
    subprocess.run([sys.executable, *args], check=True)

def main():
    key = settings.required("ANTHROPIC_API_KEY")
    if key.startswith("your-"):
        raise SystemExit("Replace the placeholder ANTHROPIC_API_KEY in backend/.env")
    if not (root / "frontend/dist/index.html").is_file():
        raise SystemExit("Build the frontend with npm ci and npm run build in frontend.")
    for port in (8000,5173):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1",port))
            except OSError:
                raise SystemExit(f"Port {port} unavailable. Stop the old server and retry.")
    os.environ.update(RELAY_WORKSPACE="1", RELAY_OFFLINE_TEST="0", AI_MODE="team", STT_PROVIDER="faster_whisper", TTS_PROVIDER="piper")
    if os.getenv("GEMINI_FALLBACK_ENABLED","false").lower() in ("true","1","yes"):
        settings.required("GEMINI_API_KEY")
        from google import genai
    model = os.getenv("RELAY_ENGLISH_MODEL") or "tiny.en"
    run("scripts/download_models.py","--model",model)
    with ExitStack() as stack:
        def start(*args):
            child = subprocess.Popen([sys.executable,"-m",*args])
            stack.callback(child.wait)
            stack.callback(child.terminate)
            return child
        server=start("uvicorn","backend.main:app","--host","127.0.0.1","--port","8000")
        http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(300):
            if server.poll() is not None:
                raise SystemExit("Backend stopped. See the startup error above.")
            try:
                with http.open("http://127.0.0.1:8000/health",timeout=2) as response:
                    health=json.load(response)
                break
            except OSError:
                time.sleep(.4)
        else:
            raise SystemExit("Model startup timed out.")
        if health.get("mode")!="team" or health.get("status")!="ok" or not all(
            health["providers"].get(k) for k in ("whisper_ready","piper_ready")
        ):
            raise SystemExit(f"Speech setup incomplete. Check models and dependencies. {health}")
        site=start("http.server","5173","--bind","127.0.0.1","--directory","frontend/dist")
        url="http://127.0.0.1:5173/"
        for _ in range(50):
            try:
                with http.open(url,timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise SystemExit("Frontend failed to start.")
        print("Whisper and Piper ready.",url,"Press Ctrl+C to stop.",flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        while site.poll() is None and server.poll() is None:
            time.sleep(.5)
        raise SystemExit("One of the servers exited.")

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
