from __future__ import annotations
import base64, io, json, math, os, signal, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]
rows = json.loads((root / "tmp_active_verify.json").read_text()); row = next(r for r in rows if r["index"] == 25)
cand = Image.open(io.BytesIO(base64.b64decode(row["candidate"]))).convert("RGB"); ref = Image.open(io.BytesIO(base64.b64decode(row["reference"]))).convert("RGB")
data = base64.b64encode((root / "projects/templates/template_active_inference/output/figures/si_tmaze_actions.png").read_bytes()).decode()
css = "html,body{margin:0;padding:0;width:1280px;height:88469px;background:#f8f8f8;overflow:visible}"
def page(body): return f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"
img = f"<img data-native-figure='25' alt='' src='data:image/png;base64,{data}'"

def run(label, html):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); f = td / "p.html"; f.write_text(html)
        prof = td / "prof"; prof.mkdir(); err = open(td / "err", "wb")
        proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            p, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
            client = DevTools(p, route, time.monotonic() + 120)
            tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]; session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
            client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
            client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
            client.call("Page.navigate", {"url": f.as_uri()}, session=session)
            for _ in range(100):
                time.sleep(0.1)
                v = client.call("Runtime.evaluate", {"expression": "document.readyState + ':' + (document.images[0]?.complete?1:0)", "returnByValue": True}, session=session)["result"].get("value")
                if v == "complete:1": break
            val = json.loads(client.call("Runtime.evaluate", {"expression": "JSON.stringify((()=>{const r=document.images[0].getBoundingClientRect();return [r.x,r.y+scrollY,r.width,r.height,document.documentElement.scrollHeight]})())", "returnByValue": True}, session=session)["result"]["value"])
            print(label, "geom", val, flush=True)
            shot = None
            for yoff in range(0, int(val[4]), 16000):
                hh = min(16000, int(val[4]) - yoff)
                im = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": yoff, "width": 1280, "height": hh, "scale": 1}}, session=session)
                if yoff == (int(val[1]) // 16000) * 16000:
                    shot = Image.open(io.BytesIO(base64.b64decode(im["data"]))).convert("RGB")
            x, y, w, h, _ = val; tile_y = (int(y) // 16000) * 16000
            left, top = math.floor(x + 0.5), math.floor(y + 0.5) - tile_y
            crop = shot.crop((left, top, left + cand.width, top + cand.height))
            out = {}
            for name, target in (("cand", cand), ("ref", ref)):
                diff = ImageChops.difference(crop, target); out[name] = (sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:]), max(hi for lo, hi in diff.getextrema()))
            print(label, "diff", out, flush=True)
        finally:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close()

run("abs_min", page(f"{img} style='position:absolute;left:298px;top:78916.203125px;width:684px;height:auto;background:transparent;border:none;padding:0;margin:0'/>"))
run("flow_min", page(f"<div style='height:78916.203125px;width:1px;margin:0;padding:0;border:0'></div><div style='width:760px;height:326.734375px;margin:0 0 0 260px;padding:0;border:0;overflow:visible'>{img} style='display:block;width:684px;height:auto;background:transparent;border:0;padding:0;margin:0px 0 0 38px;outline:1px solid #bdc3c7;'/></div>"))
run("flow_min_no_outline", page(f"<div style='height:78916.203125px;width:1px;margin:0;padding:0;border:0'></div><div style='width:760px;height:326.734375px;margin:0 0 0 260px;padding:0;border:0;overflow:visible'>{img} style='display:block;width:684px;height:auto;background:transparent;border:0;padding:0;margin:0px 0 0 38px;'/></div>"))
