from __future__ import annotations
import base64, io, math, os, re, shutil, signal, subprocess, sys, tempfile, threading, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint

root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; out = root / "projects/templates/template_active_inference/output"
class H(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def run_page(url, width, height, tile_y, clip_h, expr, wait_expr="document.readyState", max_wait=20.0):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
        proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            port, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
            client = DevTools(port, route, time.monotonic() + max_wait + 30)
            tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", session=session)
            client.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
            client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
            client.call("Page.navigate", {"url": url}, session=session)
            deadline = time.monotonic() + max_wait
            val = None
            while time.monotonic() < deadline:
                r = client.call("Runtime.evaluate", {"expression": wait_expr, "returnByValue": True}, session=session)["result"]
                if r.get("value"):
                    val = r["value"]; break
                time.sleep(0.2)
            if val is None:
                raise RuntimeError("timeout waiting for page condition; state=" + str(client.call("Runtime.evaluate", {"expression": "document.readyState+':'+(window.MathJax?.startup?.document?.math?.length||-1)", "returnByValue": True}, session=session)["result"].get("value")))
            time.sleep(0.5)
            val = client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"]["value"]
            print("val", val, flush=True)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": width, "height": clip_h, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            return val, shot
        finally:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close()

with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir(); os.symlink(out / "figures", td / "figures"); os.symlink(out / "web" / "assets", td / "web" / "assets")
    shutil.copy(out / "web" / "favicon.ico", td / "web" / "favicon.ico")
    html = (out / "web" / "index.html").read_text()
    html = html.replace("https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js", "mjx.js")
    html = html.replace(' integrity="sha384-2BWc4dVaHADUocwKrUrK9u3iDwHxVMKXWEcoRmUkXYSFKhAsgVAYClu9ydNuo5Oz" crossorigin="anonymous"', "")
    (td / "web" / "mjx.js").write_text(Path("/tmp/mjx.js").read_text())
    (td / "web" / "index.html").write_text(html)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(H, directory=str(td)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_port
    try:
        expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();const pr=img.parentElement.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],parent:[pr.x,pr.y+scrollY,pr.width,pr.height],docH:document.documentElement.scrollHeight,mj:window.MathJax?.startup?.document?.math?.length||0};})()'''
        wait = "document.readyState==='complete' && (window.MathJax?.startup?.document?.math?.length||0)>0"
        val, cand_shot = run_page(f"http://127.0.0.1:{port}/web/index.html", 1280, 900, 64000, 16000, expr, wait, max_wait=30)
        x, y, w, h = val["box"]; px, py, pw, ph = val["parent"]
        frac = y - math.floor(y)
        src = base64.b64encode((out / "figures/si_tmaze_actions.png").read_bytes()).decode()
        simple = td / "simple.html"
        simple.write_text(f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;padding:0;width:1280px;height:88469px;background:#f8f8f8;overflow:visible}}</style></head><body>
<div style="height:{20+frac}px;width:1px;margin:0;padding:0;border:0"></div>
<div style="width:{pw}px;height:{ph}px;margin:0 0 0 {px}px;padding:0;border:0;overflow:visible">
<img src="data:image/png;base64,{src}" style="display:block;width:{w}px;height:auto;background:transparent;border:0;padding:0;margin:0 0 0 {x-px}px;border:0;outline:1px solid #bdc3c7;"/>
</div></body></html>''')
        sexpr = '''(()=>{const img=document.images[0];const r=img.getBoundingClientRect();const pr=img.parentElement.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],parent:[pr.x,pr.y+scrollY,pr.width,pr.height]};})()'''
        sval, simple_shot = run_page(simple.as_uri(), 1280, 900, 0, 400, sexpr, "document.readyState==='complete'", 10)
        sx, sy, sw, sh = sval["box"]; sl = math.floor(sx + 0.5); st = math.floor(sy + 0.5)
        cw = math.floor(x + w + 0.5) - math.floor(x + 0.5); ch = math.floor(y + h + 0.5) - math.floor(y + 0.5)
        simple_crop = simple_shot.crop((sl, st, sl + cw, st + ch))
        # capture candidate crop from tile 64000
        tile_y = (int(y)//16000)*16000
        if tile_y != 64000:
            val, cand_shot = run_page(f"http://127.0.0.1:{port}/web/index.html", 1280, 900, tile_y, 16000, expr, wait, max_wait=30)
            x, y, w, h = val["box"]; px, py, pw, ph = val["parent"]
        left = math.floor(x + 0.5); top = math.floor(y + 0.5) - tile_y
        cand_crop = cand_shot.crop((left, top, left + cw, top + ch))
        diff = ImageChops.difference(cand_crop, simple_crop)
        changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
        print("mathjax_candidate_vs_simple_changed", changed, "max", max(hi for lo, hi in diff.getextrema()), "box", [x,y,w,h], flush=True)
    finally:
        srv.shutdown()
