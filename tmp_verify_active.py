from __future__ import annotations
import base64, io, json, math, os, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageChops

root = Path.cwd()
rows = json.loads((root / "tmp_active_verify.json").read_text())
chrome = os.environ["CHROME_EXECUTABLE_PATH"]
failures = []
for row in rows:
    idx = row["index"]
    x, y, w, h = row["box"]
    px, py, pw, ph = row["parent_box"]
    frac = y - math.floor(y)
    local_y = 20 + frac
    parent_local_y = local_y + (py - y)
    spacer = parent_local_y
    src = base64.b64encode((root / "projects/templates/template_active_inference/output/web" / row["src"]).read_bytes()).decode()
    lx = x - px
    ly = y - py
    html = f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;padding:0;width:1280px;height:{math.ceil(local_y+ph+50)}px;background:#f8f8f8;overflow:hidden}}</style></head><body>
<div style="height:{spacer}px;width:1px;margin:0;padding:0;border:0"></div>
<div style="width:{pw}px;height:{ph}px;margin:0 0 0 {px}px;padding:0;border:0;overflow:visible">
<img src="data:image/png;base64,{src}" style="display:block;width:{w}px;height:auto;background:transparent;border:0;padding:0;margin:{ly}px 0 0 {lx}px;border:0;outline:1px solid #bdc3c7;"/>
</div></body></html>'''
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        page = td / "page.html"
        page.write_text(html)
        profile = td / "profile"
        out = td / "shot.png"
        cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
               "--force-device-scale-factor=1", f"--user-data-dir={profile}", f"--window-size=1280,{math.ceil(local_y+ph+50)}",
               f"--screenshot={out}", page.as_uri()]
        proc = subprocess.run(cmd, capture_output=True, timeout=60)
        if proc.returncode != 0 or not out.exists():
            failures.append(f"idx{idx}: chrome failed rc={proc.returncode} {proc.stderr[-200:]!r}")
            continue
        shot = Image.open(out).convert("RGB")
        cand = Image.open(io.BytesIO(base64.b64decode(row["candidate"]))).convert("RGB")
        ref = Image.open(io.BytesIO(base64.b64decode(row["reference"]))).convert("RGB")
        left = math.floor(x + 0.5)
        top = math.floor(local_y + 0.5)
        crop = shot.crop((left, top, left + cand.width, top + cand.height))
        vals = {}
        for name, target in (("cand", cand), ("ref", ref)):
            diff = ImageChops.difference(crop, target)
            changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
            mx = max(hi for lo, hi in diff.getextrema())
            vals[name] = (changed, mx)
        print(f"idx{idx} cand={vals['cand']} ref={vals['ref']}", flush=True)
        if vals["cand"][1] > 2:
            failures.append(f"idx{idx}: flow reference does not match artifact candidate {vals}")
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
print("ALL_FLOW_MATCH")
