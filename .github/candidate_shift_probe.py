import base64
import json
import math
import os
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
work = Path(tempfile.mkdtemp())
web_dir = Path(
    "projects/templates/template_gold_refinement/output/web"
).resolve()
index = (web_dir / "index.html").read_text()

# Build variant HTML files in the web dir so relative assets resolve.
variants = {}
variants["control"] = (index, "")
# no MathJax loader/config script
nomath = index
nomath = nomath.replace(
    '<script defer=""  type="text/javascript" src="https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js" integrity="sha384-2BWc4dVaHADUocwKrUrK9u3iDwHxVMKXWEcoRmUkXYSFKhAsgVAYClu9ydNuo5Oz" crossorigin="anonymous"></script>',
    "",
)
# remove data-template-mathjax-config script content? leave config but no loader
variants["no_mathjax"] = (nomath, "")
# CSS overrides
css_variants = {
    "text_rendering_auto": "body, p, span, code, a, strong, em { text-rendering: auto !important; }",
    "font_kerning_none": "body, p, span, code, a, strong, em { font-kerning: none !important; }",
    "font_synthesis_none": "body, p, span, code, a, strong, em { font-synthesis: none !important; }",
    "lineheight_px": "body { line-height: 25.6px !important; }",
    "letter_spacing_zero": "body * { letter-spacing: 0px !important; }",
}
for name, css in css_variants.items():
    variants[name] = (index, f"const st=document.createElement('style');st.textContent={json.dumps(css)};document.head.append(st);")
# JS mutations removing structure before measuring
js_variants = {
    "remove_tables": "document.querySelectorAll('.table-scroll, table').forEach(e=>e.remove());",
    "remove_math": "document.querySelectorAll('mjx-container, .math').forEach(e=>e.remove());",
    "remove_figures": "document.querySelectorAll('figure').forEach(e=>e.remove());",
    "remove_links": "document.querySelectorAll('a').forEach(e=>e.remove());",
    "remove_code": "document.querySelectorAll('code').forEach(e=>e.remove());",
}
for name, js in js_variants.items():
    variants[name] = (index, js)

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
try:
    for _ in range(300):
        if port_file.exists() and port_file.read_text().strip():
            break
        time.sleep(0.1)
    lines = port_file.read_text().splitlines()
    port = lines[0]
    ws_path = lines[1] if len(lines) > 1 else "/devtools/browser"
    cdp = CDP(f"ws://127.0.0.1:{port}{ws_path}")
    url = "about:blank"
    target = cdp.call("Target.createTarget", {"url": url})["targetId"]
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
                "Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session
            )
            val = res.get("result", {}).get("value")
            if val == "ready":
                ready = True
                break
            if isinstance(val, str) and val.startswith("ERR"):
                print(name, val[:200])
                break
            time.sleep(0.1)
        if not ready:
            print(name, "not ready")
            continue
        if mutate:
            cdp.call(
                "Runtime.evaluate",
                {"expression": mutate + " new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))", "awaitPromise": True},
                session=session,
            )
        info = cdp.call(
            "Runtime.evaluate",
            {
                "expression": """(()=>{
                  let found=null;
                  const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
                  let t; while((t=w.nextNode())){
                    if(t.data.includes('The selected evaluation gate terms')){found=t;break;}
                  }
                  if(!found)return JSON.stringify({error:'text missing'});
                  const idx=found.data.indexOf('The selected');
                  const r=document.createRange();r.setStart(found,idx);r.setEnd(found,idx+1);
                  const b=r.getBoundingClientRect();
                  return JSON.stringify({x:b.x,y:b.y,w:b.width,h:b.height,text:found.data.slice(idx,idx+4),hgt:document.documentElement.scrollHeight});
                })()""",
                "returnByValue": True,
            },
            session=session,
        )
        data = json.loads(info.get("result", {}).get("value", "{}"))
        if "error" in data:
            print(name, data)
            continue
        x, y = data["x"], data["y"]
        cy = max(0, math.floor(y) - 8)
        shot = cdp.call(
            "Page.captureScreenshot",
            {
                "format": "png",
                "captureBeyondViewport": True,
                "clip": {"x": 0, "y": cy, "width": 1280, "height": 40, "scale": 1},
            },
            session=session,
        )
        im = np.array(
            Image.open(BytesIO(base64.b64decode(shot["data"]))).convert("RGB")
        ).astype(int)
        x0, x1 = int(x), int(x) + 25
        mask = (np.abs(im[:, x0:x1] - 248).max(axis=2) > 2)
        rows = [i for i in range(mask.shape[0]) if mask[i].any()]
        top = (rows[0] + cy) if rows else None
        B = y + 14
        fl = int(math.floor(B))
        exp = -12 if (B % 1) < 0.5 else -11
        actual = (top - fl) if top is not None else None
        print(
            name,
            "y",
            round(y, 4),
            "frac",
            round(B % 1, 4),
            "top",
            top,
            "offset",
            actual,
            "expected",
            exp,
            "MATCH" if actual == exp else "SHIFT",
            "h",
            data["hgt"],
        )
finally:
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
