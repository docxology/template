from __future__ import annotations
import base64, io, json, math, os, shutil, signal, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; out = root / "projects/templates/template_active_inference/output"
rows = json.loads((root / "tmp_active_verify.json").read_text()); row = next(r for r in rows if r["index"] == 25)
cand = Image.open(io.BytesIO(base64.b64decode(row["candidate"]))).convert("RGB"); ref = Image.open(io.BytesIO(base64.b64decode(row["reference"]))).convert("RGB")
class H(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir(); os.symlink(out / "figures", td / "figures"); os.symlink(out / "web" / "assets", td / "web" / "assets"); shutil.copy(out / "web" / "favicon.ico", td / "web" / "favicon.ico"); shutil.copy(out / "web" / "index.html", td / "web" / "index.html")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(H, directory=str(td))); threading.Thread(target=srv.serve_forever, daemon=True).start(); port = srv.server_port
    prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
    try:
        p, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
        client = DevTools(p, route, time.monotonic() + 240)
        tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]; session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
        client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
        client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
        client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
        client.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/web/index.html"}, session=session)
        for i in range(60):
            time.sleep(1)
            r = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,mjx:document.querySelectorAll('mjx-container').length,ver:window.MathJax?.version||null,fonts:document.fonts.status,speech:document.querySelectorAll('mjx-speech').length})", "returnByValue": True}, session=session)["result"].get("value")
            if '"ready":"complete"' in r and '"mjx":97' in r and '"fonts":"loaded"' in r: break
        time.sleep(1)
        def ev(expr):
            return client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"].get("value")
        def cap(label):
            val = json.loads(ev('''JSON.stringify((()=>{const im=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=im.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight,sp:document.querySelectorAll('mjx-speech').length};})())'''))
            y = val["box"][1]; tile_y = (int(y)//16000)*16000; hh = min(16000, int(val["docH"]) - tile_y)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": 1280, "height": hh, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            x, yy, w, h = val["box"]; left = math.floor(x + 0.5); top = math.floor(yy + 0.5) - tile_y
            crop = shot.crop((left, top, left + cand.width, top + cand.height))
            outv={}
            for name, target in (("cand", cand), ("ref", ref)):
                diff = ImageChops.difference(crop, target); outv[name] = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
            print(label, val, outv, flush=True)
        def set_css(css):
            ev("(()=>{let s=document.getElementById('tmp-css');if(!s){s=document.createElement('style');s.id='tmp-css';document.head.appendChild(s)}s.textContent=%s;return 1})()" % json.dumps(css))
            time.sleep(0.25)
        cap("baseline")
        variants = [
            ("z0", "mjx-speech{z-index:0!important}"),
            ("zauto", "mjx-speech{z-index:auto!important}"),
            ("opacity0", "mjx-speech{opacity:0!important}"),
            ("visibility_hidden", "mjx-speech{visibility:hidden!important}"),
            ("display_contents", "mjx-speech{display:contents!important}"),
            ("position_static", "mjx-speech{position:static!important;display:inline!important}"),
            ("size_zero", "mjx-speech{width:0!important;height:0!important;overflow:hidden!important}"),
            ("inset_auto", "mjx-speech{left:auto!important;top:auto!important;right:auto!important;bottom:auto!important}"),
            ("inset_zero_box", "mjx-speech{left:auto!important;top:auto!important;right:auto!important;bottom:auto!important;width:0!important;height:0!important;overflow:hidden!important}"),
            ("pointer_none", "mjx-speech{pointer-events:none!important}"),
            ("transform_z", "mjx-speech{transform:translateZ(0)!important}"),
            ("contain_strict", "mjx-speech{contain:strict!important}"),
            ("display_block", "mjx-speech{display:block!important}"),
            ("clip", "mjx-speech{clip-path:inset(50%)!important}"),
            ("has_speech_static", "mjx-container[has-speech='true']{position:static!important}"),
        ]
        for name, css in variants:
            set_css(css); cap(name)
        set_css("mjx-speech{display:none!important}"); cap("display_none")
        set_css(""); cap("restored")
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close(); srv.shutdown()
