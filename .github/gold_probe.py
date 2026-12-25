import base64
import collections
import gzip
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import websocket
from PIL import Image

chrome = None
for c in [
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]:
    if Path(c).exists():
        chrome = c
        break
print("chrome", chrome)
assert chrome
work = Path(tempfile.mkdtemp())

raw = gzip.decompress(Path(".github/gold_source.html.gz").read_bytes()).decode()
raw = re.sub(r"<script[^>]*data-source-mathjax[^>]*>\s*</script>", "", raw)
raw = raw.replace(" data-source-equation", "")
raw = raw.replace(
    "</head>",
    "<style>.math{display:none}</style><script>"
    "addEventListener('error',e=>{globalThis.__probe_error=String(e.error&&e.error.stack||e.message)});"
    "addEventListener('unhandledrejection',e=>{globalThis.__probe_error=String(e.reason&&e.reason.stack||e.reason)});"
    "</script><script>"
    + Path(".github/gold_observer.js").read_text()
    + "</script></head>",
    1,
)
ref_path = work / "ref.html"
ref_path.write_text(raw)
cand_path = Path(
    "projects/templates/template_gold_refinement/output/web/index.html"
).resolve()
print("cand path", cand_path, cand_path.exists())

targets = []
for m in re.finditer(
    r'<span data-source-glyph[^>]*data-target="\[([0-9.]+), ([0-9.]+)\]"', raw
):
    targets.append((float(m.group(1)), float(m.group(2))))
print("targets", len(targets))


class CDP:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=60, suppress_origin=True)
        self.id = 0
        self.events = []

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
            self.events.append(data)


def capture(path, width, height, kind):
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
        # browser ws path is second line normally
        cdp = CDP(f"ws://127.0.0.1:{port}{ws_path}")
        target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        session = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})[
            "sessionId"
        ]
        cdp.call("Page.enable", session=session)
        cdp.call(
            "Emulation.setDeviceMetricsOverride",
            {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False},
            session=session,
        )
        cdp.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
        cdp.call("Page.navigate", {"url": path.as_uri()}, session=session)
        deadline = time.time() + 120
        while time.time() < deadline:
            if kind == "ref":
                expr = (
                    "(()=>{const t=document.querySelector('#native-browser-observation')?.textContent;"
                    "return t?'ready':(globalThis.__probe_error?('ERR: '+globalThis.__probe_error):null);})()"
                )
            else:
                expr = (
                    "(()=>{if(document.readyState!=='complete')return null;"
                    "if(window.templateSourceFontsPromise&&!window.templateSourceFontsLoaded){"
                    "window.templateSourceFontsLoaded=true;window.templateSourceFontsPromise.then(()=>{window.__fontsReady=true}).catch(e=>{window.__probe_error=String(e)});return null;}"
                    "if(window.templateSourceFontsPromise&&!window.__fontsReady&&!window.__probe_error)return null;"
                    "if(window.MathJax&&MathJax.startup&&MathJax.startup.promise&&!window.__mjReady){"
                    "window.__mjReady=true;MathJax.startup.promise.then(()=>{window.__mjDone=true}).catch(e=>{window.__probe_error=String(e)});return null;}"
                    "if(window.__mjReady&&!window.__mjDone&&!window.__probe_error)return null;"
                    "return window.__probe_error?('ERR: '+window.__probe_error):'ready';})()"
                )
            res = cdp.call(
                "Runtime.evaluate",
                {"expression": expr, "returnByValue": True},
                session=session,
            )
            val = res.get("result", {}).get("value")
            if val == "ready":
                print(kind, "ready")
                break
            if isinstance(val, str) and val.startswith("ERR:"):
                print(kind, val[:500])
                break
            time.sleep(0.2)
        else:
            print(kind, "wait timeout")
        if kind == "cand":
            info = cdp.call(
                "Runtime.evaluate",
                {
                    "expression": "JSON.stringify({mjx:document.querySelectorAll('mjx-math').length,math:document.querySelectorAll('.math').length,h:document.documentElement.scrollHeight,fonts:document.fonts.status})",
                    "returnByValue": True,
                },
                session=session,
            )
            print(kind, "info", info.get("result", {}).get("value"))
        time.sleep(1)
        stitched = Image.new("RGB", (width, height))
        y_offset = 0
        tile_limit = 16000
        while y_offset < height:
            slice_h = min(tile_limit, height - y_offset)
            shot = cdp.call(
                "Page.captureScreenshot",
                {
                    "format": "png",
                    "captureBeyondViewport": True,
                    "clip": {
                        "x": 0,
                        "y": y_offset,
                        "width": width,
                        "height": slice_h,
                        "scale": 1,
                    },
                },
                session=session,
            )
            with Image.open(BytesIO(base64.b64decode(shot["data"]))) as tile:
                tile.load()
                stitched.paste(tile.convert("RGB"), (0, y_offset))
            y_offset += slice_h
        stitched.save(work / f"{kind}.png")
        cdp.call("Browser.close")
        proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


capture(ref_path, 1280, 63143, "ref")
capture(cand_path, 1280, 63143, "cand")
C = np.array(Image.open(work / "cand.png").convert("RGB")).astype(int)
R = np.array(Image.open(work / "ref.png").convert("RGB")).astype(int)
print("shapes", C.shape, R.shape)

ys = sorted({round(y, 4) for x, y in targets})
stats = collections.Counter()
byband = collections.defaultdict(collections.Counter)
fail_examples = []
for y in ys:
    xs = [x for x, yy in targets if abs(yy - y) < 0.01]
    x0 = max(0, int(min(xs)) - 2)
    x1 = min(C.shape[1], 1020)
    y0 = int(math.floor(y)) - 2
    y1 = int(math.ceil(y)) + 25
    if y0 < 0 or y1 >= C.shape[0]:
        continue
    c = C[y0:y1, x0:x1]
    rr = R[y0:y1, x0:x1]
    if np.abs(rr - c).max() <= 2:
        k = "same"
    elif np.abs(rr[1:] - c[:-1]).max() <= 2:
        k = "down1"
    elif np.abs(rr[:-1] - c[1:]).max() <= 2:
        k = "up1"
    else:
        k = "other"
    stats[k] += 1
    byband[int(y // 5000) * 5000][k] += 1
    if k != "same" and len(fail_examples) < 60:
        fail_examples.append((y, round(y % 1, 4), k, round(x0, 1)))
print("STATS", dict(stats))
print("FAIL EXAMPLES", fail_examples)
# Compare each unique target line: is candidate exactly ref shifted up1? same? else
import collections as _c
byfrac=_c.defaultdict(_c.Counter)
sameys=[]
for y in ys:
    xs=[x for x, yy in targets if abs(yy-y)<0.01]
    x0=max(0,int(min(xs))-2); x1=min(C.shape[1],1100)
    y0=int(math.floor(y))-3; y1=int(math.ceil(y))+22
    if y0<0 or y1>=C.shape[0]: continue
    c=C[y0:y1,x0:x1]; rr=R[y0:y1,x0:x1]
    if np.abs(rr-c).max()<=2: k="same"
    elif np.abs(rr[1:]-c[:-1]).max()<=2: k="down1"
    else: k="other"
    byfrac[round(y%1,4)][k]+=1
    if k=="same" and (y%1)>=0.5 and len(sameys)<30: sameys.append(y)
print("BYFRAC_SAME>=.5", sameys)
for f in sorted(byfrac):
    if f>=0.5: print("FRAC",f,dict(byfrac[f]))
for b in sorted(byband):
    print(b, dict(byband[b]))
