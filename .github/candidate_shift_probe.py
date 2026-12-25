import base64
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
variants["control"] = (index, "")
muts = {'p_flow_root': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='display:flow-root';", 'p_table': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='display:table';", 'p_inline_block': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='display:inline-block';", 'p_grid': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='display:grid';", 'p_contain_layout': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='contain:layout';", 'p_contain_strict': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='contain:strict';", 'p_clip_path': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='clip-path:inset(0)';", 'p_mask_image': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='mask-image:linear-gradient(#000,#000)';", 'p_transform_3d': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='transform:translate3d(0,0,0)';", 'p_translate': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='translate:0 0';", 'p_rotate': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='rotate:0deg';", 'p_scale': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='scale:1';", 'p_zoom': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='zoom:1';", 'p_overflow_clip': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='overflow:clip';", 'p_container_type': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='container-type:inline-size';", 'p_relative_top0': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();p.style.cssText='position:relative;top:0px';", 'p_transform_preserve_size': "const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes('The selected evaluation gate terms'))break;}const p=t.parentElement.closest('p');const pr=p.getBoundingClientRect();const h=pr.height;p.style.cssText='transform:translateZ(0)';p.style.height=h+'px';"}
for name, js in muts.items():
    variants[name] = (index, "(()=>{" + js + "})()")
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
                      return JSON.stringify({x:b.x,y:b.y,w:b.width,h:b.height,ptop:pr&&pr.y,mtop:mr&&mr.y,lh:cs.lineHeight,fs:cs.fontSize,bodyPad:getComputedStyle(document.body).paddingTop,scrollY:window.scrollY,md:document.querySelectorAll('.math.display').length,mjc:document.querySelectorAll('mjx-c').length,fonts:document.fonts.size,mjx:[...document.querySelectorAll('mjx-container')].length});
                    })()""",
                    "returnByValue": True,
                },
                session=session,
            )
            return json.loads(info.get("result", {}).get("value", "{}"))

        if name == "control":
            dbg = cdp.call("Runtime.evaluate", {"expression": """(()=>{
            const c=document.querySelector('mjx-container');
            const counts={};for(const n of document.querySelectorAll('mjx-container *')){const t=n.tagName.toLowerCase();counts[t]=(counts[t]||0)+1;}
            const rel=[];for(const n of document.querySelectorAll('main *')){const s=getComputedStyle(n);if(s.position!=='static')rel.push(n.tagName.toLowerCase());}
            return JSON.stringify({attrs:[...c.attributes].map(a=>[a.name,a.value]),html:c.outerHTML.slice(0,500),counts,relCount:rel.length,relTop:Object.entries(rel.reduce((a,x)=>{a[x]=(a[x]||0)+1;return a;},{})).sort((a,b)=>b[1]-a[1]).slice(0,15),speech:document.querySelectorAll('mjx-speech').length,assist:document.querySelectorAll('mjx-assistive-mml').length,mathChildren:c.children.length,childTags:[...c.children].map(x=>x.tagName.toLowerCase())});
            })()""", "returnByValue": True}, session=session)
            print("DBG3", dbg.get("result", {}).get("value"), flush=True)
        data = measure()
        if "error" in data:
            print(name, data, flush=True)
            continue
        # Shift body padding fractionally so the target baseline fraction is .96875.
        desired = 0.96875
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
        x, y = data["x"], data["y"]
        cy = max(0, math.floor(y) - 4)
        shot = cdp.call(
            "Page.captureScreenshot",
            {
                "format": "png",
                "captureBeyondViewport": True,
                "clip": {
                    "x": max(0, int(x)),
                    "y": cy,
                    "width": 30,
                    "height": 28,
                    "scale": 1,
                },
            },
            session=session,
        )
        im = np.array(
            Image.open(BytesIO(base64.b64decode(shot["data"]))).convert("RGB")
        ).astype(int)
        mask = np.abs(im - 248).max(axis=2) > 2
        rows = [i for i in range(mask.shape[0]) if mask[i].any()]
        top = (rows[0] + cy) if rows else None
        B = y + 14
        fl = int(math.floor(B))
        exp = -12 if (B % 1) < 0.5 else -11
        actual = (top - fl) if top is not None else None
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
            "y", round(y, 4),
            "ptop", round(data.get("ptop") if isinstance(data.get("ptop"),(int,float)) else -1, 4),
            "mtop", round(data.get("mtop") if isinstance(data.get("mtop"),(int,float)) else -1, 4),
            "y-ptop", round(y - data.get("ptop", 0), 4),
            "md", data.get("md"), "mjc", data.get("mjc"), "fonts", data.get("fonts"), "mjx", data.get("mjx"), "lh", data.get("lh"), "pad", data.get("bodyPad"),
            "frac", round(B % 1, 4),
            "offset", actual,
            "expected", exp,
            "MATCH" if actual == exp else "SHIFT",
            clone_info,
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
