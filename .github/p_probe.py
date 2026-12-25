import base64
import collections
import html as H
import json
import math
import re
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
font = base64.b64encode(
    Path("infrastructure/rendering/assets/fonts/liberation/LiberationSerif-Regular.ttf").read_bytes()
).decode()
text = "The selected evaluation gate terms are intentionally narrower than peer review and they check source ownership token coverage figure registration claim support and rendering integrity before review."
N = 120
cand_css = """<style>
html{color:#1a1a1a;background-color:#fdfdfd}
body{margin:0 auto;padding:20px;hyphens:auto;overflow-wrap:break-word;text-rendering:optimizeLegibility;font-kerning:normal;font-family:'Liberation Serif','Times New Roman',serif;line-height:1.6;width:min(100%,800px);max-width:800px;background-color:#f8f8f8;color:#1a1a1a;box-sizing:border-box}
.c{font-size:16px;margin:1em 0;padding:0;line-height:1.6}
main{min-width:0}
</style>"""
divs = "<main>" + "".join(f'<p class="c"><span class="t">{text}</span></p>' for _ in range(N)) + "</main>"
cand_font = (
    '<script>window.__fontPromise=(async()=>{const raw=Uint8Array.from(atob("'
    + font
    + '"),c=>c.charCodeAt(0));const f=new FontFace("Liberation Serif",raw.buffer,{weight:"400",style:"normal"});await f.load();document.fonts.add(f);await document.fonts.ready;})();</script>'
)
cand_js = """<script>
addEventListener('load', async()=>{
 await window.__fontPromise; await document.fonts.ready;
 const out=[];
 for(const d of document.querySelectorAll('.t')){
  const w=document.createTreeWalker(d,NodeFilter.SHOW_TEXT);const t=w.nextNode();
  const r=document.createRange();r.setStart(t,0);r.setEnd(t,1);const b=r.getBoundingClientRect();
  out.push([b.x,b.y,b.width,b.height]);
 }
 const pre=document.createElement('pre');pre.id='info';pre.textContent=JSON.stringify(out);document.body.append(pre);
});
</script>"""
cand = f'<!doctype html><html><head><meta charset="utf-8">{cand_css}{cand_font}</head><body>{divs}{cand_js}</body></html>'
(work / "cand.html").write_text(cand)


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
        time.sleep(2)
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


def run(args):
    return subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1"] + args,
        capture_output=True,
        text=True,
        timeout=180,
    )


# measure candidate layout at viewport 900 via CDP print? Use CLI dump-dom with window 900? Range y depends only width; height doesn't matter for flow.
# But use headless dump with window 1280,900 and body scroll works; dump-dom still full DOM.
r = run(["--window-size=1280,900", "--virtual-time-budget=3000", "--dump-dom", (work / "cand.html").as_uri()])
m = re.search(r'<pre id="info">(.*?)</pre>', r.stdout, re.S)
rects = json.loads(H.unescape(m.group(1)))
print("rects", len(rects), rects[:2], rects[-1])
height = int(rects[-1][1]) + 100
text_esc = H.escape(text)
ref_css = """<style>
html,body{margin:0;padding:0;width:1280px;height:__H__px;background:#f8f8f8;overflow:visible;text-rendering:optimizeLegibility}
[data-source-glyph]{position:absolute;left:0;top:0;width:max-content;white-space:normal;font-kerning:normal;font-variant-ligatures:normal;font-synthesis:none;letter-spacing:normal;word-spacing:0px;text-transform:none;text-shadow:none;text-rendering:optimizeLegibility;direction:ltr;writing-mode:horizontal-tb;line-height:normal}
i{display:inline-block;width:0;height:0;padding:0;margin:0;vertical-align:baseline}
</style>""".replace(
    "__H__", str(height)
)
spans = []
targets = [[r[0], r[1]] for r in rects]
for target in targets:
    spans.append(
        f"""<span data-source-glyph data-target="{json.dumps(target)}" style="font-family:SourceFont1;font-size:16.0px;font-weight:400;font-style:normal;color:#1a1a1a;white-space:normal;overflow-wrap:break-word;word-break:normal;hyphens:auto;line-height:25.6px;"><span style="background:transparent;">{text_esc}</span><span style="color:transparent;text-decoration:none;white-space:normal"> </span><i></i></span>"""
    )
ref_font = (
    '<script>window.__fontPromise=(async()=>{const raw=Uint8Array.from(atob("'
    + font
    + '"),c=>c.charCodeAt(0));const f=new FontFace("SourceFont1",raw.buffer,{weight:"400",style:"normal"});await f.load();document.fonts.add(f);await document.fonts.ready;})();</script>'
)
ref_js = """<script>
addEventListener('load', async()=>{
 await window.__fontPromise; await document.fonts.ready;
 for(const e of document.querySelectorAll('[data-source-glyph]')){
  const t=JSON.parse(e.getAttribute('data-target'));
  const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);const first=w.nextNode();
  const r=document.createRange();r.setStart(first,0);r.setEnd(first,1);const b=r.getBoundingClientRect();
  e.style.left=(t[0]-b.x)+'px';e.style.top=(t[1]-b.y)+'px';
 }
});
</script>"""
ref = f'<!doctype html><html><head><meta charset="utf-8">{ref_css}{ref_font}</head><body>{"".join(spans)}{ref_js}</body></html>'
(work / "ref.html").write_text(ref)
print("height", height)
capture(work / "cand.html", 1280, height, "cand")
capture(work / "ref.html", 1280, height, "ref")
C = np.array(Image.open(work / "cand.png").convert("RGB")).astype(int)
R = np.array(Image.open(work / "ref.png").convert("RGB")).astype(int)
counts = collections.Counter()
firstfail = None
for idx, (x, y, w, h) in enumerate(rects):
    yy = int(y)
    x0 = max(0, int(x) - 2)
    x1 = min(C.shape[1], int(x + 180))
    y0 = yy - 3
    y1 = yy + 23
    if y1 >= C.shape[0]:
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
    counts[k] += 1
    if k != "same" and firstfail is None:
        firstfail = (idx, y, round(y % 1, 4), k)
print("CDP COUNTS", dict(counts), "firstfail", firstfail)
