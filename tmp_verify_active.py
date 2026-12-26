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
        time.sleep(2)
        print("loadstate", i, r, flush=True)
        def ev(expr):
            return client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"].get("value")
        print("SPEECHINFO", ev('''JSON.stringify((()=>{
          const im=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');
          const sl=[...document.querySelectorAll('mjx-speech')];
          return {count:sl.length, samples:sl.slice(0,3).map(e=>{const cs=getComputedStyle(e),r=e.getBoundingClientRect();return {outer:e.outerHTML.slice(0,300),style:[cs.color,cs.opacity,cs.clipPath,cs.clip,cs.overflow,cs.textIndent,cs.zIndex,cs.pointerEvents,cs.background,cs.border,cs.outline,cs.whiteSpace,cs.transform,cs.contentVisibility,cs.contain,cs.inset,cs.top,cs.left,cs.right,cs.bottom].join('|'),parent:e.parentElement?.tagName+'#'+e.parentElement?.id+'.'+e.parentElement?.className,display:cs.display,visibility:cs.visibility,position:cs.position,fontSize:cs.fontSize,rect:[r.x,r.y,r.width,r.height],aria:e.getAttribute('aria-roledescription')}}), imgParentChain:(()=>{let a=im;const out=[];while(a&&out.length<8){const cs=getComputedStyle(a),r=a.getBoundingClientRect();out.push({tag:a.tagName,cls:a.className,id:a.id,style:a.getAttribute('style'),transform:cs.transform,willChange:cs.willChange,contain:cs.contain,opacity:cs.opacity,rect:[r.x,r.y,r.width,r.height]});a=a.parentElement}return out})(), doc:{innerWidth,docClientWidth:document.documentElement.clientWidth,bodyClientWidth:document.body.clientWidth,bodyScrollWidth:document.body.scrollWidth,docScrollWidth:document.documentElement.scrollWidth,docH:document.documentElement.scrollHeight,bodyH:document.body.scrollHeight,overflowX:getComputedStyle(document.documentElement).overflowX,bodyOverflowX:getComputedStyle(document.body).overflowX}};
        })())'''), flush=True)
        def cap(label):
            val = json.loads(ev('''JSON.stringify((()=>{const im=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=im.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight,sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth};})())'''))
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
        ev("document.querySelectorAll('mjx-speech').forEach(e=>e.style.display='none'); 1"); time.sleep(0.3); cap("A_speech_none")
        ev("document.querySelectorAll('mjx-speech').forEach(e=>e.style.display=''); 1"); time.sleep(0.3); cap("B_speech_restore")
        ev("(()=>{const d=document.createElement('div');d.style.cssText='position:absolute;left:0;top:0;width:1px;height:1px';document.body.appendChild(d);d.remove();return 1})()"); time.sleep(0.3); cap("C_add_remove_div")
        ev("document.body.style.backgroundColor='rgb(248, 248, 248)'; 1"); time.sleep(0.3); cap("D_body_bg")
        ev("document.body.style.outline='0 solid transparent'; 1"); time.sleep(0.3); cap("E_body_outline")
        ev("document.body.style.display='none'; void document.body.offsetHeight; document.body.style.display=''; 1"); time.sleep(0.3); cap("F_body_display_toggle")
        ev("document.documentElement.style.transform='translateZ(0)'; 1"); time.sleep(0.3); cap("G_html_transform")
        ev("document.querySelectorAll('mjx-speech').forEach(e=>e.style.visibility='hidden'); 1"); time.sleep(0.3); cap("H_speech_hidden_after")
    finally:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except Exception: pass
        proc.wait(); err.close(); srv.shutdown()
