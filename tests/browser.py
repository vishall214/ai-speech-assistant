"""Local offline regression. Requires playwright and chromium. Build frontend first."""

import os, sys, subprocess, time, pathlib
from playwright.sync_api import sync_playwright

root = pathlib.Path(__file__).resolve().parents[1]
os.chdir(root)
py = sys.executable
backend_port = os.getenv("RELAY_BACKEND_PORT", "8000")
frontend_port = os.getenv("RELAY_FRONTEND_PORT", "5173")
frontend_origin = f"http://localhost:{frontend_port}"
ui = subprocess.Popen(
    [py, "-m", "http.server", frontend_port, "--bind", "127.0.0.1", "-d", "frontend/dist"],
    stderr=subprocess.DEVNULL,
)
server = subprocess.Popen(
    [py, "-m", "uvicorn", "main:app", "--port", backend_port, "--log-level", "warning"],
    cwd="backend",
    env=dict(os.environ, RELAY_OFFLINE_TEST="1", FRONTEND_ORIGIN=frontend_origin),
)
try:
    time.sleep(2)
    assert ui.poll() is None and server.poll() is None
    subprocess.run(
        [py, "smoke.py"],
        cwd="backend",
        env=dict(
            os.environ,
            RELAY_BACKEND_PORT=backend_port,
            RELAY_FRONTEND_ORIGIN=frontend_origin,
        ),
        check=True,
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROME_BIN") or None,
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
            ],
        )
        p = browser.new_page(viewport={"width": 1280, "height": 840})
        p.set_default_timeout(5000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.add_init_script("""window.sockets=[];window.events=[];window.starts=0;window.stops=0
        const stop=AudioBufferSourceNode.prototype.stop
        AudioBufferSourceNode.prototype.stop=function(...a){window.stops++;return stop.apply(this,a)}
        window.earlyLeak=false
        new MutationObserver(()=>{
            if(document.querySelector('.assistant') && (!window.playctx || playctx.currentTime<scheduled))
              window.earlyLeak=true
        }).observe(document,{subtree:true,childList:true})
        window.WebSocket=class extends WebSocket {
          constructor(...a){super(...a);sockets.push(this)}
          send(data){if(typeof data==='string'){events.push(JSON.parse(data).type)};super.send(data)}
        }
        const start=AudioBufferSourceNode.prototype.start
        AudioBufferSourceNode.prototype.start=function(...args){
          window.starts++;if(!window.scheduled)window.scheduled=args[0];window.playctx=this.context
          return start.apply(this,args)
        }
        navigator.mediaDevices.getUserMedia=async()=>{
          const ctx=new AudioContext(),gain=ctx.createGain();let source
          const dest=ctx.createMediaStreamDestination()
          const response=await fetch('/test-speech.wav')
          const clip=await ctx.decodeAudioData(await response.arrayBuffer())
          gain.connect(dest)
          window.signal=value=>{
            source?.disconnect()
            gain.gain.value=value
            if(!value)return
            source=ctx.createBufferSource()
            source.buffer=clip
            source.connect(gain)
            start.call(source,0,0.9)
          }
          return dest.stream
        }
        """)
        p.goto(f"http://localhost:{frontend_port}")
        p.get_by_text("Demo session").wait_for()
        if os.getenv("PREVIEW"):
            p.screenshot(path="/tmp/relay.png")

        def send(text):
            p.locator("input").fill(text)
            p.locator("input").press("Enter")

        send("first")
        p.locator(".skeleton").first.wait_for()
        assert not p.locator(".assistant").count()
        assert (
            p.locator(".skeleton").first.evaluate(
                "e=>getComputedStyle(e).animationName"
            )
            != "none"
        )
        p.get_by_text("Demo reply to first").wait_for()
        assert p.evaluate("starts>=1 && playctx.currentTime>=scheduled")
        p.get_by_text("Ready to talk").wait_for()
        assert p.evaluate("starts===2 && !earlyLeak")
        p.get_by_text("Start voice").click()
        p.get_by_text("Pause mic").wait_for()
        p.get_by_text("Calibrating microphone…").first.wait_for(state="hidden")
        assert p.evaluate("!events.includes('audio_start')")
        p.evaluate("signal(1)")
        p.wait_for_function("events.includes('audio_start')")
        p.wait_for_timeout(220)
        p.evaluate("signal(0)")
        p.wait_for_function("events.includes('audio_end')")
        p.wait_for_function("starts>=4")
        p.evaluate("signal(1)")
        p.wait_for_timeout(720)
        p.evaluate("signal(0)")
        p.wait_for_function(
            "events.includes('interrupt') && events.filter(e=>e==='audio_start').length===2"
        )
        p.evaluate("signal(0)")
        assert p.evaluate("stops>=1")
        p.get_by_text("Pause mic").click()
        p.wait_for_timeout(1200)
        p.evaluate("sockets.at(-1).close()")
        p.get_by_text("Offline").wait_for()
        send("fallback")
        p.get_by_text("Demo reply to fallback").wait_for()
        p.get_by_label("Reconnect").click()
        p.get_by_text("Demo session").wait_for()
        send("reconnected")
        p.get_by_text("Demo reply to reconnected").wait_for()
        p.wait_for_timeout(200)
        p.set_viewport_size({"width": 375, "height": 812})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if os.getenv("PREVIEW"):
            p.screenshot(path="/tmp/mobile.png", full_page=True)
        p.evaluate(
            "()=>{AudioContext.prototype.decodeAudioData=async()=>{throw Error('test error')}}"
        )
        send("no playback")
        p.get_by_text("Demo reply to no playback").wait_for()
        p.get_by_text("Audio unavailable.", exact=False).wait_for()
        assert not errors, errors
        print(
            "Browser passed: skeleton, scheduled playback, hands-free, barge-in, pause, HTTP fallback, reconnect, mobile width."
        )
        browser.close()
finally:
    for proc in [server, ui]:
        proc.terminate()
        proc.wait()
