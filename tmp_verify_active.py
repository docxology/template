from __future__ import annotations
import base64, io, math, os, re, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
from infrastructure.reporting.native_format_browser_oracles import OBSERVER_SCRIPT

root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; out = root / "projects/templates/template_active_inference/output"

def run_page(html_path, width, tile_y, clip_h, expr, inject=None, wait_expr="document.readyState==='complete'", max_wait=15.0):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
        proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            port, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
            client = DevTools(port, route, time.monotonic() + max_wait + 30)
            tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", session=session)
            if inject:
                client.call("Page.addScriptToEvaluateOnNewDocument", {"source": inject}, session=session)
            client.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
            client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
            client.call("Page.navigate", {"url": html_path.as_uri()}, session=session)
            deadline = time.monotonic() + max_wait
            while time.monotonic() < deadline:
                r = client.call("Runtime.evaluate", {"expression": wait_expr, "returnByValue": True}, session=session)["result"]
                if r.get("value"): break
                time.sleep(0.2)
            else:
                raise RuntimeError("wait timeout")
            time.sleep(0.5)
            val = client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"]["value"]
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": width, "height": clip_h, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            return val, shot
        finally:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close()

with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir(); os.symlink(out / "figures", td / "figures"); os.symlink(out / "web" / "assets", td / "web" / "assets"); shutil.copy(out / "web" / "favicon.ico", td / "web" / "favicon.ico")
    html = (out / "web" / "index.html").read_text()
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)
    page = td / "web" / "index.html"; page.write_text(html)
    expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();const pr=img.parentElement.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],parent:[pr.x,pr.y+scrollY,pr.width,pr.height],docH:document.documentElement.scrollHeight};})()'''
    # baseline no observer
    val, base_shot = run_page(page, 1280, 64000, 16000, expr)
    observer = OBSERVER_SCRIPT.removeprefix("\n<script>\n").removesuffix("\n</script>\n")
    oexpr = '''(()=>{if(!document.querySelector('#native-browser-observation'))return null;const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();const pr=img.parentElement.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],parent:[pr.x,pr.y+scrollY,pr.width,pr.height],docH:document.documentElement.scrollHeight};})()'''
    oval, ob_shot = run_page(page, 1280, 64000, 16000, oexpr, inject=observer, wait_expr="!!document.querySelector('#native-browser-observation')", max_wait=20)
    print("base", val, "obs", oval, flush=True)
    x, y, w, h = val["box"]; left = math.floor(x+0.5); top = math.floor(y+0.5) - 64000; cw=math.floor(x+w+0.5)-left; ch=math.floor(y+h+0.5)-math.floor(y+0.5)
    bc = base_shot.crop((left, top, left+cw, top+ch)); oc = ob_shot.crop((left, top, left+cw, top+ch))
    diff = ImageChops.difference(bc, oc)
    changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
    print("observer_effect_changed", changed, "max", max(hi for lo, hi in diff.getextrema()), flush=True)
