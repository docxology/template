from __future__ import annotations
import base64, io, json, math, os, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageChops
import sys
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint

root = Path.cwd()
rows = json.loads((root / "tmp_active_verify.json").read_text())
chrome = os.environ["CHROME_EXECUTABLE_PATH"]
for row in rows[:1] + rows[2:3]:  # idx14 and idx25
    idx = row["index"]
    x, y, w, h = row["box"]
    px, py, pw, ph = row["parent_box"]
    lx, ly = x - px, y - py
    src = base64.b64encode((root / "projects/templates/template_active_inference/output/web" / row["src"]).read_bytes()).decode()
    height = 88469 if idx == 25 else 63930
    html = f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;padding:0;width:1280px;height:{height}px;background:#f8f8f8;overflow:visible}}</style></head><body>
<div style="height:{py}px;width:1px;margin:0;padding:0;border:0"></div>
<div style="width:{pw}px;height:{ph}px;margin:0 0 0 {px}px;padding:0;border:0;overflow:visible">
<img src="data:image/png;base64,{src}" style="display:block;width:{w}px;height:auto;background:transparent;border:0;padding:0;margin:{ly}px 0 0 {lx}px;border:0;outline:1px solid #bdc3c7;"/>
</div></body></html>'''
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); page = td / "page.html"; page.write_text(html); prof = td / "prof"; prof.mkdir()
        err = open(td / "err.log", "wb")
        proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            port, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
            client = DevTools(port, route, time.monotonic() + 60)
            tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", session=session)
            client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
            client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
            client.call("Page.navigate", {"url": page.as_uri()}, session=session)
            for _ in range(50):
                r = client.call("Runtime.evaluate", {"expression": "document.readyState+':'+document.images[0]?.complete", "returnByValue": True}, session=session)["result"].get("value")
                if r == "complete:true": break
                time.sleep(0.1)
            tile_y = (int(y) // 16000) * 16000
            clip_h = min(16000, height - tile_y)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": 1280, "height": clip_h, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            cand = Image.open(io.BytesIO(base64.b64decode(row["candidate"]))).convert("RGB")
            ref = Image.open(io.BytesIO(base64.b64decode(row["reference"]))).convert("RGB")
            left = math.floor(x + 0.5); top = math.floor(y + 0.5) - tile_y
            crop = shot.crop((left, top, left + cand.width, top + cand.height))
            vals = {}
            for name, target in (("cand", cand), ("ref", ref)):
                diff = ImageChops.difference(crop, target)
                changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
                mx = max(hi for lo, hi in diff.getextrema())
                vals[name] = (changed, mx)
            print(f"idx{idx} y={y} cand={vals['cand']} ref={vals['ref']}", flush=True)
        finally:
            import signal
            try: os.killpg(proc.pid, signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close()
