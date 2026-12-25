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
nomath = index.replace(
    '<script defer=""  type="text/javascript" src="https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js" integrity="sha384-2BWc4dVaHADUocwKrUrK9u3iDwHxVMKXWEcoRmUkXYSFKhAsgVAYClu9ydNuo5Oz" crossorigin="anonymous"></script>',
    "",
)
variants["no_mathjax"] = (nomath, "")
css_variants = {
    "text_rendering_auto": "body, p, span, code, a, strong, em { text-rendering: auto !important; }",
    "font_kerning_none": "body, p, span, code, a, strong, em { font-kerning: none !important; }",
    "font_synthesis_none": "body, p, span, code, a, strong, em { font-synthesis: none !important; }",
    "lineheight_px": "body { line-height: 25.6px !important; }",
}
for name, css in css_variants.items():
    variants[name] = (
        index,
        f"const st=document.createElement('style');st.textContent={json.dumps(css)};document.head.append(st);",
    )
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
                    + " new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))",
                    "awaitPromise": True,
                },
                session=session,
            )
        info = cdp.call(
            "Runtime.evaluate",
            {
                "expression": """(()=>{
                  const out=[];
                  const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
                  let t;
                  while((t=w.nextNode())){
                    if(!t.data.startsWith('The '))continue;
                    const el=t.parentElement;
                    if(!el)continue;
                    const cs=getComputedStyle(el);
                    if(cs.fontSize!=='16px'||cs.fontWeight!=='400'||!cs.fontFamily.includes('Liberation Serif'))continue;
                    const r=document.createRange();r.setStart(t,0);r.setEnd(t,1);
                    const b=r.getBoundingClientRect();
                    if(b.width<=0)continue;
                    out.push([b.x,b.y]);
                  }
                  return JSON.stringify(out);
                })()""",
                "returnByValue": True,
            },
            session=session,
        )
        pts = json.loads(info.get("result", {}).get("value", "[]"))
        hgt = cdp.call("Page.getLayoutMetrics", session=session)["cssContentSize"]["height"]
        hgt = int(max(900, hgt))
        tiles = []
        yoff = 0
        while yoff < hgt:
            sh = min(16000, hgt - yoff)
            shot = cdp.call(
                "Page.captureScreenshot",
                {
                    "format": "png",
                    "captureBeyondViewport": True,
                    "clip": {"x": 0, "y": yoff, "width": 1280, "height": sh, "scale": 1},
                },
                session=session,
            )
            with Image.open(BytesIO(base64.b64decode(shot["data"]))) as tile:
                tile.load()
                tiles.append((yoff, np.array(tile.convert("RGB")).astype(int)))
            yoff += sh
        full = np.zeros((hgt, 1280, 3), dtype=np.int16)
        for yoff, arr in tiles:
            full[yoff:yoff + arr.shape[0]] = arr
        counts = {"match": 0, "shift": 0, "other": 0}
        examples = []
        for x, y in pts:
            y0 = max(0, math.floor(y) - 6)
            y1 = min(hgt, math.floor(y) + 26)
            x0 = max(0, int(x))
            x1 = min(1280, x0 + 30)
            if y1 <= y0 or x1 <= x0:
                counts["other"] += 1
                continue
            im = full[y0:y1, x0:x1]
            mask = np.abs(im - 248).max(axis=2) > 2
            rows = [i for i in range(mask.shape[0]) if mask[i].any()]
            if not rows:
                counts["other"] += 1
                continue
            top = rows[0] + y0
            B = y + 14
            fl = int(math.floor(B))
            exp = -12 if (B % 1) < 0.5 else -11
            actual = top - fl
            if actual == exp:
                counts["match"] += 1
            elif actual == exp - 1:
                counts["shift"] += 1
                if len(examples) < 4:
                    examples.append((round(y, 2), round(y % 1, 4)))
            else:
                counts["other"] += 1
        print(name, "n", len(pts), counts, "shift_ex", examples, flush=True)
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
