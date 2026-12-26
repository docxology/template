from __future__ import annotations
import base64, io, math, os, signal, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint

root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; proj = root / "projects/templates/template_active_inference/output"
src = base64.b64encode((proj / "figures/si_tmaze_actions.png").read_bytes()).decode()
html = f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;padding:0;width:1280px;height:600px;background:#f8f8f8;overflow:hidden}}</style></head><body>
<img src="data:image/png;base64,{src}" style="display:block;width:684px;height:auto;margin:20px 0 0 298px;background:transparent;border:0;padding:0;outline:1px solid #bdc3c7;"/></body></html>'''
with tempfile.TemporaryDirectory() as td:
    td = Path(td); page = td / "page.html"; page.write_text(html); prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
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
        for _ in range(100):
            r = client.call("Runtime.evaluate", {"expression": "document.readyState+':'+document.images[0]?.complete", "returnByValue": True}, session=session)["result"].get("value")
            if r == "complete:true": break
            time.sleep(0.1)
        def cap():
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": 0, "width": 1280, "height": 600, "scale": 1}}, session=session)
            return Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB").crop((298, 20, 982, 347))
        before = cap()
        js = '''(()=>{try{let n=0;for(const i of document.images){if(i.complete&&i.naturalWidth>0){const c=document.createElement("canvas");c.width=i.naturalWidth;c.height=i.naturalHeight;c.getContext("2d").drawImage(i,0,0);const u=c.toDataURL("image/png");n++;}}return {n};}catch(e){return {error:String(e)};}})()'''
        res = client.call("Runtime.evaluate", {"expression": js, "returnByValue": True}, session=session)["result"]
        print("js", res, flush=True)
        time.sleep(0.5)
        after = cap()
        diff = ImageChops.difference(before, after)
        changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
        print("canvas_draw_effect", changed, "max", max(hi for lo, hi in diff.getextrema()), flush=True)
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close()
