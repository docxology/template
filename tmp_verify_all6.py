from __future__ import annotations
import base64, io, json, math, os, shutil, signal, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; out = root / "projects/templates/template_active_inference/output"
rows = json.loads((root / "tmp_active_verify.json").read_text())
targets = {r["index"]: Image.open(io.BytesIO(base64.b64decode(r["reference"]))).convert("RGB") for r in rows}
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
            r = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,mjx:document.querySelectorAll('mjx-container').length,ver:window.MathJax?.version||null,fonts:document.fonts.status})", "returnByValue": True}, session=session)["result"].get("value")
            if '"ready":"complete"' in r and '"mjx":97' in r and '"fonts":"loaded"' in r: break
        time.sleep(1)
        def ev(expr):
            return client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"].get("value")
        ev("(()=>{const s=document.createElement('style');s.textContent='mjx-speech{z-index:0!important;pointer-events:none!important}';document.head.appendChild(s);return 1})()")
        time.sleep(0.3)
        # capture all tiles and crop all rows from DOM
        boxes = json.loads(ev('''JSON.stringify((()=>{const ims=[...document.images];return {docH:document.documentElement.scrollHeight, imgs:ims.map((im,i)=>({i,src:im.getAttribute('src'),alt:im.getAttribute('alt'),box:(r=>[r.x,r.y+scrollY,r.width,r.height])(im.getBoundingClientRect())}))}})())'''))
        print("docH", boxes["docH"], flush=True)
        # map source row index to DOM image index by src and alt empty matching row order? Find by src+alt=='' occurrence order among all images? Use old dom mapping: row index corresponds to DOM image index! Check.
        tiles = {}
        for yoff in range(0, int(boxes["docH"]), 16000):
            hh = min(16000, int(boxes["docH"]) - yoff)
            im = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": yoff, "width": 1280, "height": hh, "scale": 1}}, session=session)
            tiles[yoff] = Image.open(io.BytesIO(base64.b64decode(im["data"]))).convert("RGB")
        for r in rows:
            idx = r["index"]; im = boxes["imgs"][idx]
            x,y,w,h = im["box"]
            print("row", idx, im["src"], "alt_empty", im["alt"]=="", "box", im["box"], "expected", r["box"], flush=True)
            tile_y = (int(y)//16000)*16000
            left, top = math.floor(x+0.5), math.floor(y+0.5)-tile_y
            tgt = targets[idx]
            crop = tiles[tile_y].crop((left, top, left+tgt.width, top+tgt.height))
            d = ImageChops.difference(crop, tgt)
            changed = sum(ImageChops.lighter(d.split()[0], ImageChops.lighter(d.split()[1], d.split()[2])).histogram()[3:])
            print("  diff", changed, max(hi for lo,hi in d.getextrema()), flush=True)
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close(); srv.shutdown()
