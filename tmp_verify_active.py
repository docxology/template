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
        client = DevTools(p, route, time.monotonic() + 180)
        tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]; session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
        client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
        client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
        client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
        client.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/web/index.html"}, session=session)
        for i in range(60):
            time.sleep(1)
            r = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,mjx:document.querySelectorAll('mjx-container').length,ver:window.MathJax?.version||null,fonts:document.fonts.status})", "returnByValue": True}, session=session)["result"].get("value")
            if '"ready":"complete"' in r and '"mjx":97' in r and '"fonts":"loaded"' in r: break
        time.sleep(2)
        info = client.call("Runtime.evaluate", {"expression": '''JSON.stringify((()=>{
          const out={styleTags:[...document.querySelectorAll('style')].map(s=>[s.id,s.getAttribute('data-mjx-style')||null,s.textContent.length]), imgRules:[], globalRules:[]};
          for(const sh of document.styleSheets){let rules;try{rules=sh.cssRules}catch(e){continue}
            for(const rule of rules){const txt=rule.cssText||'';
              if(/img/i.test(txt) && !/mjx-mglyph/.test(txt)) out.imgRules.push(txt.slice(0,400));
              if(/transform|filter|opacity|will-change|contain|image-rendering|zoom|perspective/.test(txt) && !/mjx-mglyph/.test(txt)) out.globalRules.push(txt.slice(0,300));
            }}
          return out;})())''', "returnByValue": True}, session=session)["result"]["value"]
        print("CSSINFO", info[:5000], flush=True)
        # helper capture crop current img
        def cap(label):
            expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight};})()'''
            val = client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"]["value"]
            y = val["box"][1]; tile_y = (int(y)//16000)*16000; hh = min(16000, int(val["docH"]) - tile_y)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": 1280, "height": hh, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            x, yy, w, h = val["box"]; left = math.floor(x + 0.5); top = math.floor(yy + 0.5) - tile_y
            crop = shot.crop((left, top, left + cand.width, top + cand.height))
            outv={}
            for name, target in (("cand", cand), ("ref", ref)):
                diff = ImageChops.difference(crop, target); outv[name] = (sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:]), max(hi for lo, hi in diff.getextrema()))
            print(label, val, outv, flush=True)
        cap("baseline")
        client.call("Runtime.evaluate", {"expression": "for(const s of document.querySelectorAll('mjx-assistive-mml,mjx-speech'))s.remove(); document.querySelectorAll('mjx-container *').forEach(e=>{if(e.shadowRoot)e.shadowRoot.innerHTML='';}); 1", "returnByValue": True}, session=session)
        time.sleep(0.3); cap("no_shadow_or_assistive")
        client.call("Runtime.evaluate", {"expression": "document.querySelectorAll('mjx-container').forEach(e=>e.style.visibility='hidden'); 1", "returnByValue": True}, session=session)
        time.sleep(0.3); cap("mjx_visibility_hidden")
        client.call("Runtime.evaluate", {"expression": "document.querySelectorAll('mjx-container').forEach(e=>e.style.display='none'); 1", "returnByValue": True}, session=session)
        time.sleep(0.3); cap("mjx_display_none")
        client.call("Runtime.evaluate", {"expression": "for(const s of document.querySelectorAll('style')){if(s.textContent.includes('mjx-container'))s.remove()} 1", "returnByValue": True}, session=session)
        time.sleep(0.3); cap("no_mjx_style")
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close(); srv.shutdown()
