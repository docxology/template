import collections
import gzip
import math
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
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
print("source len", len(raw))
# Remove equation assets/attributes so no local mathjax assets are needed.
raw = re.sub(r"<script[^>]*data-source-mathjax[^>]*>\s*</script>", "", raw)
raw = raw.replace(" data-source-equation", "")
raw = raw.replace(
    "</head>",
    "<style>.math{display:none}</style><script>"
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
print("fonts", (cand_path.parent / "assets/source-web-fonts.js").exists())


def run(args):
    return subprocess.run(
        [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
        ]
        + args,
        capture_output=True,
        text=True,
        timeout=300,
    )


# parse line targets
targets = []
for m in re.finditer(
    r'<span data-source-glyph[^>]*data-target="\[([0-9.]+), ([0-9.]+)\]"', raw
):
    targets.append((float(m.group(1)), float(m.group(2))))
print("targets", len(targets), targets[:2], targets[-2:])

H = 63143
for name, path, budget in [
    ("ref", ref_path, 8000),
    ("cand", cand_path, 12000),
]:
    r = run(
        [
            f"--window-size=1280,{H}",
            f"--virtual-time-budget={budget}",
            f"--screenshot={work / (name + '.png')}",
            path.as_uri(),
        ]
    )
    print(name, "shot", r.returncode, r.stderr[-300:])
    out = work / (name + ".png")
    if out.exists():
        im = Image.open(out)
        print(name, "size", im.size)
C = np.array(Image.open(work / "cand.png").convert("RGB")).astype(int)
R = np.array(Image.open(work / "ref.png").convert("RGB")).astype(int)
print("shapes", C.shape, R.shape)

# group target y values into visual lines (unique y rounded)
ys = sorted({round(y, 4) for x, y in targets})
stats = collections.Counter()
byband = collections.defaultdict(collections.Counter)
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
print("STATS", dict(stats))
for b in sorted(byband):
    print(b, dict(byband[b]))
