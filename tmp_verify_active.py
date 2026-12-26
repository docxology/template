from __future__ import annotations
import base64, io, json, math, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; out = root / "projects/templates/template_active_inference/output"
rows = json.loads((root / "tmp_active_verify.json").read_text()); row = next(r for r in rows if r["index"] == 25)
with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir(); os.symlink(out / "figures", td / "figures"); os.symlink(out / "web" / "assets", td / "web" / "assets"); shutil.copy(out / "web" / "favicon.ico", td / "web" / "favicon.ico")
    mjx = (out / "web" / "index.html").read_text().replace("https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js", "mjx.js").replace(' integrity="sha384-2BWc4dVaHADUocwKrUrK9u3iDwHxVMKXWEcoRmUkXYSFKhAsgVAYClu9ydNuo5Oz" crossorigin="anonymous"', "").replace('displayOverflow: "scale"', 'displayOverflow: "linebreak"')
    (td / "web" / "mjx.js").write_text(Path("/tmp/mjx.js").read_text()); page = td / "web" / "index.html"; page.write_text(mjx)
    prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
    try:
        port, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
        client = DevTools(port, route, time.monotonic() + 120)
        tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
        client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
        client.call("Page.addScriptToEvaluateOnNewDocument", {"source": "window.__errs=[];addEventListener('error',e=>__errs.push(String(e.message||e.error||e)));addEventListener('unhandledrejection',e=>__errs.push(String(e.reason&&e.reason.stack||e.reason||e)));"}, session=session)
        client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
        client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
        client.call("Page.navigate", {"url": page.as_uri()}, session=session)
        for i in range(30):
            time.sleep(2)
            r = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,mj:window.MathJax?.startup?.document?.math?.length||0,ver:window.MathJax?.version||null,mjx:document.querySelectorAll('mjx-container').length,h:document.documentElement.scrollHeight,errs:window.__errs})", "returnByValue": True}, session=session)["result"].get("value")
            print(i, r, flush=True)
            if '"mj":' in r and not r.split('"mj":')[1].startswith('0,'):
                break
        expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight,mj:window.MathJax?.startup?.document?.math?.length||0};})()'''
        val = client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"]["value"]
        print("val", val, flush=True)
        y = val["box"][1]; tile_y = (int(y)//16000)*16000
        shot = None
        for yoff in range(0, 88469, 16000):
            hh = min(16000, 88469 - yoff)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": yoff, "width": 1280, "height": hh, "scale": 1}}, session=session)
            tile = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            if yoff == tile_y:
                shot = tile
            print("captured", yoff, hh, flush=True)
        cand = Image.open(io.BytesIO(base64.b64decode(row["candidate"]))).convert("RGB")
        ref = Image.open(io.BytesIO(base64.b64decode(row["reference"]))).convert("RGB")
        x, yy, w, h = val["box"]; left = math.floor(x + 0.5); top = math.floor(yy + 0.5) - tile_y
        crop = shot.crop((left, top, left + cand.width, top + cand.height))
        for name, target in (("cand", cand), ("ref", ref)):
            diff = ImageChops.difference(crop, target); changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
            print(name, changed, max(hi for lo, hi in diff.getextrema()), flush=True)
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close()
