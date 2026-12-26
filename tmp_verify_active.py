from __future__ import annotations
import base64, io, json, math, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint

root = Path.cwd()
chrome = os.environ["CHROME_EXECUTABLE_PATH"]
proj = root / "projects/templates/template_active_inference/output"

def launch(html_path: Path, width: int, height: int, tile_y: int, clip_h: int, rect_expr: str):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
        proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            port, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
            client = DevTools(port, route, time.monotonic() + 60)
            tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", session=session)
            client.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
            client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
            client.call("Page.navigate", {"url": html_path.as_uri()}, session=session)
            for _ in range(100):
                r = client.call("Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True}, session=session)["result"].get("value")
                if r == "complete": break
                time.sleep(0.1)
            time.sleep(0.5)
            val = client.call("Runtime.evaluate", {"expression": rect_expr, "returnByValue": True}, session=session)["result"]["value"]
            print("rect", val, flush=True)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": width, "height": clip_h, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            return val, shot
        finally:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close()

def crop(shot, val, tile_y):
    x, y, w, h = val["box"]
    left = math.floor(x + 0.5); top = math.floor(y + 0.5) - tile_y
    return shot.crop((left, top, left + math.floor(x + w + 0.5) - left, top + math.floor(y + h + 0.5) - math.floor(y + 0.5)))

with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir();
    os.symlink(proj / "figures", td / "figures")
    os.symlink(proj / "web" / "assets", td / "web" / "assets")
    html = (proj / "web" / "index.html").read_text()
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)
    page = td / "web" / "index.html"; page.write_text(html)
    expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();const pr=img.parentElement.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],parent:[pr.x,pr.y+scrollY,pr.width,pr.height],docH:document.documentElement.scrollHeight};})()'''
    # first probe docH via a quick launch? use 88469 fixed tile 64000 height 16000
    tile_y = 64000; clip_h = 16000
    val, cand_shot = launch(page, 1280, 900, tile_y, clip_h, expr)
    x, y, w, h = val["box"]; px, py, pw, ph = val["parent"]
    frac = y - math.floor(y); local_y = 20 + frac
    src = base64.b64encode((proj / "web" / "../figures/si_tmaze_actions.png").resolve().read_bytes()).decode()
    simple = td / "simple.html"
    simple.write_text(f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;padding:0;width:1280px;height:88469px;background:#f8f8f8;overflow:visible}}</style></head><body>
<div style="height:{20+frac}px;width:1px;margin:0;padding:0;border:0"></div>
<div style="width:{pw}px;height:{ph}px;margin:0 0 0 {px}px;padding:0;border:0;overflow:visible">
<img src="data:image/png;base64,{src}" style="display:block;width:{w}px;height:auto;background:transparent;border:0;padding:0;margin:0 0 0 {x-px}px;border:0;outline:1px solid #bdc3c7;"/>
</div></body></html>''')
    # simple needs find img via expr; adjust expr for simple image
    sexpr = '''(()=>{const img=document.images[0];const r=img.getBoundingClientRect();const pr=img.parentElement.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],parent:[pr.x,pr.y+scrollY,pr.width,pr.height],docH:document.documentElement.scrollHeight};})()'''
    sval, simple_shot = launch(simple, 1280, 900, 0, 400, sexpr)
    # Crop from simple at local coordinates
    sx, sy, sw, sh = sval["box"]; sl = math.floor(sx + 0.5); st = math.floor(sy + 0.5)
    simple_crop = simple_shot.crop((sl, st, sl + math.floor(x + w + 0.5) - math.floor(x + 0.5), st + math.floor(y + h + 0.5) - math.floor(y + 0.5)))
    cand_crop = crop(cand_shot, val, tile_y)
    # artifact
    base = Path("/tmp")
    diff = ImageChops.difference(cand_crop, simple_crop)
    changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
    print("candidate_page_vs_simple_changed", changed, "max", max(hi for lo, hi in diff.getextrema()), flush=True)
