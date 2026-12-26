from __future__ import annotations
import base64, io, json, math, os, re, shutil, signal, subprocess, sys, tempfile, threading, time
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

def run(html_path, port, width=1280):
    prof = html_path.parent.parent / ("prof-" + html_path.stem); shutil.rmtree(prof, ignore_errors=True); prof.mkdir(); err = open(html_path.parent.parent / (html_path.stem + ".err"), "wb")
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
    try:
        p, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
        client = DevTools(p, route, time.monotonic() + 120)
        tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]; session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
        client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
        client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
        client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
        client.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/web/{html_path.name}"}, session=session)
        for i in range(40):
            time.sleep(0.5)
            r = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,mjx:document.querySelectorAll('mjx-container').length,ver:window.MathJax?.version||null,fonts:document.fonts.status})", "returnByValue": True}, session=session)["result"].get("value")
            if '"ready":"complete"' in r and '"fonts":"loaded"' in r:
                if html_path.stem in ("mathjax_only","full") and '"mjx":97' not in r: continue
                break
        time.sleep(2)
        expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight};})()'''
        val = client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"]["value"]
        y = val["box"][1]; tile_y = (int(y)//16000)*16000; shot = None
        for yoff in range(0, int(val["docH"]), 16000):
            hh = min(16000, int(val["docH"]) - yoff)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": yoff, "width": 1280, "height": hh, "scale": 1}}, session=session)
            if yoff == tile_y: shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
        x, yy, w, h = val["box"]; left = math.floor(x + 0.5); top = math.floor(yy + 0.5) - tile_y
        crop = shot.crop((left, top, left + cand.width, top + cand.height))
        out = {}
        for name, target in (("cand", cand), ("ref", ref)):
            diff = ImageChops.difference(crop, target); out[name] = (sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:]), max(hi for lo, hi in diff.getextrema()))
        print(html_path.stem, val, out, flush=True)
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close()

with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir(); os.symlink(out / "figures", td / "figures"); os.symlink(out / "web" / "assets", td / "web" / "assets"); shutil.copy(out / "web" / "favicon.ico", td / "web" / "favicon.ico")
    base = (out / "web" / "index.html").read_text()
    stripped = re.sub(r"<script\b[^>]*>.*?</script>", "", base, flags=re.S)
    (td / "web" / "stripped.html").write_text(stripped)
    fonts_only = stripped.replace("</head>", '<script data-template-source-font-loader src="assets/source-web-fonts.js"></script></head>')
    (td / "web" / "fonts_only.html").write_text(fonts_only)
    # mathjax_only: keep config and external cdn script, remove source-web-fonts script tag
    mathjax_only = base.replace('<script data-template-source-font-loader src="assets/source-web-fonts.js"></script>', '')
    (td / "web" / "mathjax_only.html").write_text(mathjax_only)
    (td / "web" / "full.html").write_text(base)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(H, directory=str(td))); threading.Thread(target=srv.serve_forever, daemon=True).start(); port = srv.server_port
    try:
        for name in ["stripped", "fonts_only", "mathjax_only", "full"]:
            run(td / "web" / f"{name}.html", port)
    finally:
        srv.shutdown()
