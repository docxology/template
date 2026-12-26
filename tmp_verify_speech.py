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
        client = DevTools(p, route, time.monotonic() + 240)
        tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]; session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
        client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
        client.call("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
        client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
        client.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/web/index.html"}, session=session)
        for i in range(60):
            time.sleep(1)
            r = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,mjx:document.querySelectorAll('mjx-container').length,ver:window.MathJax?.version||null,fonts:document.fonts.status,speech:document.querySelectorAll('mjx-speech').length})", "returnByValue": True}, session=session)["result"].get("value")
            if '"ready":"complete"' in r and '"mjx":97' in r and '"fonts":"loaded"' in r: break
        time.sleep(1)
        def ev(expr):
            return client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"].get("value")
        info = json.loads(ev('''JSON.stringify((()=>{
          const im=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');
          const ir=im.getBoundingClientRect();
          window.__sp=[...document.querySelectorAll('mjx-speech')];
          const rows=window.__sp.map((e,idx)=>{const r=e.getBoundingClientRect(),cs=getComputedStyle(e),b=getComputedStyle(e,'::before'),a=getComputedStyle(e,'::after');return {idx,y:r.y+scrollY,x:r.x,w:r.width,h:r.height,content:e.textContent,pseudo:[b.content,a.content],prop:e.constructor.name,shadow:!!e.shadowRoot,boxShadow:cs.boxShadow,filter:cs.filter,backdrop:cs.backdropFilter,mask:cs.maskImage,blend:cs.mixBlendMode,isolation:cs.isolation,textDecoration:cs.textDecorationLine,textShadow:cs.textShadow,transform:cs.transform,translate:cs.translate,scale:cs.scale,rotate:cs.rotate}}) ;
          const near=rows.filter(r=>r.y>63000&&r.y<81000);
          const overlap=rows.filter(r=>r.x<298+684&&r.x+r.w>298&&r.y<ir.y+ir.height&&r.y+r.h>ir.y);
          return {total:rows.length,overlapCount:overlap.length,overlap:overlap.slice(0,20),nearCount:near.length,overlapBoxes:overlap.map(r=>[r.idx,r.x,r.y,r.w,r.h]),pseudoSet:[...new Set(rows.flatMap(r=>r.pseudo))],shadowCount:rows.filter(r=>r.shadow).length,boxShadowSet:[...new Set(rows.map(r=>r.boxShadow))],filterSet:[...new Set(rows.map(r=>r.filter))],imgRect:[ir.x,ir.y+scrollY,ir.width,ir.height]};
        })())'''))
        print("INFO", info, flush=True)
        ev("window.scrollTo(0, 78600); 1"); time.sleep(0.2)
        pts = ev('''JSON.stringify(document.elementsFromPoint(554, 78930-78600).slice(0,10).map(e=>e.tagName+'.'+e.className+'#'+e.id))''')
        print("ELEMENTS_AT_DIFF", pts, flush=True)
        ev("window.scrollTo(0, 0); 1"); time.sleep(0.2)
        def cap():
            val = json.loads(ev('''JSON.stringify((()=>{const im=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=im.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight};})())'''))
            y = val["box"][1]; tile_y = (int(y)//16000)*16000; hh = min(16000, int(val["docH"]) - tile_y)
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": 1280, "height": hh, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            x, yy, w, h = val["box"]; left = math.floor(x + 0.5); top = math.floor(yy + 0.5) - tile_y
            crop = shot.crop((left, top, left + cand.width, top + cand.height))
            outv={}
            for name, target in (("cand", cand), ("ref", ref)):
                diff = ImageChops.difference(crop, target); outv[name] = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
            return outv
        def set_hidden(indices):
            arr = json.dumps(indices)
            ev(f"window.__sp.forEach((e,i)=>e.style.display={arr}.includes(i)?'none':''); 1")
            time.sleep(0.15)
        def flips(indices):
            set_hidden(indices); r=cap(); print("TEST", len(indices), indices[:5], r, flush=True); return r['ref']==0 and r['cand']>0
        set_hidden([]); print("BASE", cap(), flush=True)
        print("all flips", flips(list(range(97))), flush=True)
        # find tile-range overlap things
        ov = info.get('overlapBoxes') or []
        print("overlap idx", ov, flush=True)
        # test each overlap element individually
        for idx,x,y,w,h in ov:
            print("single overlap", idx, flips([idx]), flush=True)
        # binary search single element in halves
        cur = list(range(97))
        set_hidden([])
        if flips(cur):
            for _ in range(8):
                if len(cur) <= 1: break
                mid = len(cur)//2
                left, right = cur[:mid], cur[mid:]
                if flips(left):
                    cur = left
                elif flips(right):
                    cur = right
                else:
                    print("NEITHER_HALF_FLIPS", len(left), len(right), flush=True)
                    # try sequential single candidates? stop
                    break
            print("MINIMAL", cur, flush=True)
        set_hidden([])
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close(); srv.shutdown()
