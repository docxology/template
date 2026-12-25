import base64
import re
import json
import math
import shutil
import subprocess
import tempfile
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import websocket
from PIL import Image

chrome = "/usr/bin/google-chrome"
web_dir = Path("projects/templates/template_gold_refinement/output/web").resolve()
index = (web_dir / "index.html").read_text()

variants = {}
html_orig = index
variants["control"] = (html_orig, "")
mut = {
 "body_abs": "const st=document.createElement('style');st.textContent='body{position:absolute;left:0;right:0;top:0;margin:0 auto}';document.head.append(st);",
 "html_abs": "const st=document.createElement('style');st.textContent='html{position:absolute;left:0;top:0;width:1280px}';document.head.append(st);",
 "main_float": "const st=document.createElement('style');st.textContent='main{float:left;width:100%}';document.head.append(st);",
 "main_sticky": "const st=document.createElement('style');st.textContent='main{position:sticky;top:0}';document.head.append(st);",
 "main_table": "const st=document.createElement('style');st.textContent='main{display:table;width:100%}';document.head.append(st);",
 "main_inline_block": "const st=document.createElement('style');st.textContent='main{display:inline-block;width:100%}';document.head.append(st);",
 "main_overflow_auto": "const st=document.createElement('style');st.textContent='main{overflow:auto}';document.head.append(st);",
 "body_flowroot": "const st=document.createElement('style');st.textContent='body{display:flow-root}';document.head.append(st);",
 "main_abs_same_js": "const mainEl=document.querySelector('main');const mr=mainEl.getBoundingClientRect();const h=document.documentElement.scrollHeight;mainEl.style.position='absolute';mainEl.style.left=mr.x+'px';mainEl.style.top=mr.y+'px';mainEl.style.width=mr.width+'px';document.body.style.height=h+'px';",
 "main_abs_static": "const st=document.createElement('style');st.textContent='body{position:relative} main{position:absolute;left:0;right:0;top:auto;margin:0 auto;max-width:760px}';document.head.append(st);",
 "p_abs_clean": "(()=>{const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.position='absolute';p.style.left=pr.x+'px';p.style.top=pr.y+'px';p.style.width=pr.width+'px';p.style.margin='0';for(let q=p.nextElementSibling;q;q=q.nextElementSibling)q.style.visibility='hidden';})()",
}
for name, js in mut.items():
    variants[name] = (html_orig, js)

desires = {
 "body_abs": 0.96875,
 "html_abs": 0.96875,
 "main_float": 0.96875,
 "main_sticky": 0.96875,
 "main_table": 0.96875,
 "main_inline_block": 0.96875,
 "main_overflow_auto": 0.96875,
 "body_flowroot": 0.96875,
 "main_abs_same_js": 0.96875,
 "main_abs_static": 0.96875,
 "p_abs_clean": 0.96875,
}
variant_paths = {}
for name, (html, mutate) in variants.items():
    p = web_dir / f"__probe_{name}.html"
    p.write_text(html)
    variant_paths[name] = p


class CDP:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=60, suppress_origin=True)
        self.id = 0

    def call(self, method, params=None, session=None):
        self.id += 1
        msg = {"id": self.id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        self.ws.send(json.dumps(msg))
        while True:
            data = json.loads(self.ws.recv())
            if data.get("id") == self.id:
                if "error" in data:
                    raise RuntimeError(f"{method}: {data['error']}")
                return data.get("result", {})


profile = Path(tempfile.mkdtemp())
port_file = profile / "DevToolsActivePort"
proc = subprocess.Popen(
    [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--disable-background-networking",
        "--disable-extensions",
        "--disable-sync",
        "--remote-debugging-port=0",
        "--hide-scrollbars",
        f"--user-data-dir={profile}",
        "about:blank",
    ],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
cdp = None
try:
    for _ in range(300):
        if port_file.exists() and port_file.read_text().strip():
            break
        time.sleep(0.1)
    lines = port_file.read_text().splitlines()
    port = lines[0]
    ws_path = lines[1] if len(lines) > 1 else "/devtools/browser"
    cdp = CDP(f"ws://127.0.0.1:{port}{ws_path}")
    target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    session = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})[
        "sessionId"
    ]
    cdp.call("Page.enable", session=session)
    cdp.call(
        "Emulation.setDeviceMetricsOverride",
        {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False},
        session=session,
    )
    cdp.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)

    for name, (html, mutate) in variants.items():
        cdp.call("Page.navigate", {"url": variant_paths[name].as_uri()}, session=session)
        deadline = time.time() + 45
        ready = False
        while time.time() < deadline:
            expr = (
                "(()=>{if(document.readyState!=='complete')return 'loading';"
                "if(!window.__probeInit){window.__probeInit=true;"
                "window.__probeP=(async()=>{"
                "if(window.templateSourceFontsPromise) await window.templateSourceFontsPromise;"
                "if(window.MathJax&&MathJax.startup&&MathJax.startup.promise) await MathJax.startup.promise;"
                "await document.fonts.ready;"
                "})();window.__probeP.then(()=>{window.__probeReady=true}).catch(e=>{window.__probeErr=String(e)});return null;}"
                "return window.__probeReady?'ready':(window.__probeErr?'ERR '+window.__probeErr:null);})()"
            )
            res = cdp.call(
                "Runtime.evaluate",
                {"expression": expr, "returnByValue": True},
                session=session,
            )
            val = res.get("result", {}).get("value")
            if val == "ready":
                ready = True
                break
            time.sleep(0.1)
        if not ready:
            print(name, "not ready")
            continue
        if mutate:
            cdp.call(
                "Runtime.evaluate",
                {
                    "expression": mutate
                    + "; window.scrollTo(0,0); new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))",
                    "awaitPromise": True,
                },
                session=session,
            )
        def measure():
            info = cdp.call(
                "Runtime.evaluate",
                {
                    "expression": """(()=>{
                      const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
                      let t; while((t=w.nextNode())){
                        if(t.data.includes('The selected evaluation gate terms'))break;
                      }
                      if(!t)return JSON.stringify({error:'text missing'});
                      const idx=t.data.indexOf('The selected');
                      const r=document.createRange();r.setStart(t,idx);r.setEnd(t,idx+1);
                      const b=r.getBoundingClientRect();
                      const p=t.parentElement.closest('p');const main=t.parentElement.closest('main');
                      const pr=p?p.getBoundingClientRect():null;const mr=main?main.getBoundingClientRect():null;
                      const cs=getComputedStyle(t.parentElement);
                      return JSON.stringify({x:b.x,y:b.y,w:b.width,h:b.height,ptop:pr&&pr.y,mtop:mr&&mr.y,lh:cs.lineHeight,fs:cs.fontSize,bodyPad:getComputedStyle(document.body).paddingTop,bodyBox:(()=>{const q=document.body.getBoundingClientRect();return [q.x,q.y,q.width,q.height];})(),docH:document.documentElement.scrollHeight,scrollY:window.scrollY,resid:[...document.querySelectorAll('mjx-container')].reduce((a,c)=>{const r=c.getBoundingClientRect();return a+(Math.round(r.y)-r.y);},0),mjys:[...document.querySelectorAll('mjx-container')].map(c=>{const r=c.getBoundingClientRect();return [r.y,Math.round(r.y)-r.y];}),ncent:document.querySelectorAll('mjx-container').length,possums:(()=>{let all=0,before=0,nall=0,nbefore=0,over=0,nover=0;const tp=p;for(const e of document.querySelectorAll('*')){const cs=getComputedStyle(e);const b=e.getBoundingClientRect();if(cs.position!=='static'){const r=Math.round(b.y)-b.y;all+=r;nall++;if(e.compareDocumentPosition(tp)&Node.DOCUMENT_POSITION_FOLLOWING){before+=r;nbefore++;}}if(cs.overflowX!=='visible'||cs.overflowY!=='visible'){if(e.compareDocumentPosition(tp)&Node.DOCUMENT_POSITION_FOLLOWING){over+=Math.round(b.y)-b.y;nover++;}}}return [all,before,nall,nbefore,over,nover];})(),probeEq:(()=>{const e=document.querySelector('[data-probe-eq]');if(!e)return null;const b=e.getBoundingClientRect();const c=e.querySelector('mjx-container');const cs=c?getComputedStyle(c):null;return {box:[b.x,b.y,b.width,b.height],cbox:c?(()=>{const q=c.getBoundingClientRect();return [q.x,q.y,q.width,q.height];})():null,ov:cs&&[cs.overflowX,cs.overflowY,cs.display],html:e.outerHTML.slice(0,160),ht:e.outerHTML.length,mjc:e.querySelectorAll('mjx-c').length};})()});
                    })()""",
                    "returnByValue": True,
                },
                session=session,
            )
            return json.loads(info.get("result", {}).get("value", "{}"))

        if name == "control":
            dbg = cdp.call("Runtime.evaluate", {"expression": """JSON.stringify([...document.querySelectorAll('.math')].map((e,i)=>{const counts={};for(const n of e.querySelectorAll('*')){const t=n.tagName.toLowerCase();counts[t]=(counts[t]||0)+1;}const c=e.querySelector('mjx-container');return {i,cls:e.className,n:e.querySelectorAll('*').length,frac:counts['mjx-mfrac']||0,stv:counts['mjx-stretchy-v']||0,sth:counts['mjx-stretchy-h']||0,surd:counts['mjx-surd']||0,mtable:counts['mjx-mtable']||0,line:counts['mjx-line']||0,assist:counts['mjx-assistive-mml']||0,sw:c&&c.scrollWidth,cw:c&&c.clientWidth}}))""", "returnByValue": True}, session=session)
            print("DBG2", dbg.get("result", {}).get("value"), flush=True)
        data = measure()
        if "error" in data:
            print(name, data, flush=True)
            continue
        desired = desires.get(name, 0.96875)
        cur = data["y"] % 1
        delta = (desired - cur) % 1
        if delta < 0.02:
            delta += 1.0
        cdp.call(
            "Runtime.evaluate",
            {
                "expression": f"document.body.style.paddingTop = (parseFloat(getComputedStyle(document.body).paddingTop) + {delta}) + 'px'; window.scrollTo(0,0); new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))",
                "awaitPromise": True,
            },
            session=session,
        )
        data = measure()
        x = data["x"]
        y = data["y"]
        cy = max(0, math.floor(y) - 4)
        metrics = cdp.call("Page.getLayoutMetrics", session=session)
        doc_h = int(metrics["cssContentSize"]["height"])
        tile_y = (int(cy // 16000)) * 16000 if cy < doc_h else max(0, doc_h - 16000)
        tile_h = min(16000, doc_h - tile_y)
        shot = cdp.call(
            "Page.captureScreenshot",
            {
                "format": "png",
                "captureBeyondViewport": True,
                "clip": {
                    "x": 0,
                    "y": tile_y,
                    "width": 1280,
                    "height": tile_h,
                    "scale": 1,
                },
            },
            session=session,
        )
        im = np.array(
            Image.open(BytesIO(base64.b64decode(shot["data"]))).convert("RGB")
        ).astype(int)
        lx = max(0, int(x))
        sub = im[cy - tile_y:cy - tile_y + 28, lx:lx + 30]
        mask = np.abs(sub - 248).max(axis=2) > 2
        rows = [i for i in range(mask.shape[0]) if mask[i].any()]
        top = (rows[0] + cy) if rows else None
        probe_info = ""
        pe = data.get("probeEq")
        if pe and isinstance(pe.get("box"), list):
            pb = pe["box"]
            # crop clone box region from tile im if within tile
            if tile_y <= pb[1] and pb[1] + pb[3] <= tile_y + im.shape[0]:
                subp = im[max(0, int(pb[1]) - tile_y):int(pb[1] + pb[3]) - tile_y + 1, max(0, int(pb[0])):min(1280, int(pb[0] + pb[2]))]
                ink = int((np.abs(subp - 248).max(axis=2) > 2).sum()) if subp.size else -1
                probe_info = f" probe_y={pb[1]:.2f} probe_h={pb[3]:.2f} probe_ink={ink} probe_ratio={ink/max(1,subp.shape[0]*subp.shape[1]):.4f} ov={pe.get('ov')} html={pe.get('html')}"
            else:
                probe_info = f" probe_outside_tile pe={pe}"
        elif pe:
            probe_info = f" probe={pe}"
        exp_top = math.floor(y) + 2 + (1 if (y % 1) >= 0.5 else 0)
        actual_top = top
        delta_top = (actual_top - exp_top) if actual_top is not None else None
        clone_info = ""
        if name.startswith("clone_"):
            cl = cdp.call("Runtime.evaluate", {"expression": """(()=>{const e=document.querySelector('[data-probe=clone]');const tn=document.createTreeWalker(e,NodeFilter.SHOW_TEXT).nextNode();const r=document.createRange();r.setStart(tn,0);r.setEnd(tn,1);const b=r.getBoundingClientRect();return JSON.stringify([b.x,b.y]);})()""", "returnByValue": True}, session=session)
            cx, cyy = json.loads(cl["result"]["value"])
            shot2 = cdp.call("Page.captureScreenshot", {"format":"png","captureBeyondViewport":True,"clip":{"x":max(0,int(cx)),"y":max(0,math.floor(cyy)-4),"width":30,"height":28,"scale":1}}, session=session)
            im2 = np.array(Image.open(BytesIO(base64.b64decode(shot2["data"]))).convert("RGB")).astype(int)
            mask2 = np.abs(im2 - 248).max(axis=2) > 2
            rows2 = [i for i in range(mask2.shape[0]) if mask2[i].any()]
            top2 = (rows2[0] + max(0, math.floor(cyy)-4)) if rows2 else None
            clone_info = f" clone_xy=({cx:.4f},{cyy:.4f}) clone_top={top2} clone_offset={(top2 - int(math.floor(cyy+14))) if top2 else None}"
        print(
            name,
            "y", round(y, 5),
            "ptop", round(data.get("ptop", -1), 5),
            "mtop", round(data.get("mtop", -1), 5), "bodyBox", data.get("bodyBox"), "docH", data.get("docH"),
            "resid", round(data.get("resid",0),5),
            "ncent", data.get("ncent"),
            "mjys", data.get("mjys"),
            "actual_top", actual_top,
            "exp_top", exp_top,
            "delta", delta_top,
            "MATCH" if delta_top == 0 else "SHIFT",
            flush=True,
        )
finally:
    if cdp is not None:
        try:
            cdp.call("Browser.close")
        except Exception:
            pass
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
    for p in variant_paths.values():
        p.unlink(missing_ok=True)
    shutil.rmtree(profile, ignore_errors=True)
