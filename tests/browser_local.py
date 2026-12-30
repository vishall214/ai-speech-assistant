"""Run real browser, Silero, Whisper and Piper with a network-free Claude stub."""
import os, sys, time, subprocess, contextlib, urllib.request, json
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
os.chdir(root)
with contextlib.ExitStack() as stack:
    def launch(*args):
        proc=subprocess.Popen([sys.executable,*args])
        stack.callback(proc.wait)
        stack.callback(proc.terminate)
        return proc
    server=launch("tests/local_turn.py","--serve")
    site=launch("-m","http.server","5173","--bind","127.0.0.1","-d","frontend/dist")
    for _ in range(150):
        assert server.poll() is None and site.poll() is None
        try:
            health=json.load(urllib.request.urlopen("http://127.0.0.1:8000/health",timeout=1))
            assert health["status"]=="ok" and health["mode"]=="team"
            break
        except OSError: time.sleep(.25)
    else: raise TimeoutError("Local startup")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROME_BIN") or None)
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.add_init_script("""navigator.mediaDevices.getUserMedia=async()=>{
          const ctx=new AudioContext(),src=ctx.createBufferSource(),dest=ctx.createMediaStreamDestination()
          src.buffer=await ctx.decodeAudioData(await (await fetch('/test-speech.wav')).arrayBuffer())
          src.connect(dest)
          window.speak=()=>src.start()
          return dest.stream
        }""")
        page.goto("http://127.0.0.1:5173")
        page.get_by_text("Live session").wait_for()
        page.get_by_text("Start voice").click()
        page.get_by_text("Pause mic").wait_for()
        page.get_by_role("status").filter(has_text="Listening").wait_for()
        page.evaluate("speak()")
        page.locator(".assistant p").wait_for(timeout=20000)
        print(page.locator(".user p").first.inner_text(),page.locator(".assistant p").first.inner_text())
        assert "microphone" in page.locator(".user p").first.inner_text().lower()
        assert "electrical" in page.locator(".assistant p").first.inner_text()
        assert not errors and not page.get_by_text("Audio unavailable.",exact=False).count()
        browser.close()
        print("Local browser turn passed")
