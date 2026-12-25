import base64
import collections
import html as H
import json
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

font = base64.b64encode(
    Path("infrastructure/rendering/assets/fonts/liberation/LiberationSerif-Regular.ttf").read_bytes()
).decode()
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
sentence = "The formal layer is generated from the source text and its bounded ordinal interval, and every subsequent line must remain stable through wrapping. "
paras = " ".join([sentence * 8 for _ in range(40)])
cand_css = f"""<style>
@font-face{{font-family:Src;src:url(data:font/ttf;base64,{font}) format('truetype');font-weight:400}}
html{{color:#1a1a1a;background-color:#fdfdfd}}
body{{margin:0 auto;max-width:36em;padding-left:50px;padding-right:50px;padding-top:50px;padding-bottom:50px;hyphens:auto;overflow-wrap:break-word;text-rendering:optimizeLegibility;font-kerning:normal}}
body{{font-family:'Src','Times New Roman',serif;line-height:1.6;width:min(100%,800px);max-width:800px;margin:0 auto;padding:20px;background-color:#f8f8f8;color:#1a1a1a;overflow-wrap:break-word}}
.c{{font-size:16px;margin:0;padding:0}}
p{{margin:0 0 1em 0}}
</style>"""
# one long wrapped text node in a paragraph, plus blank separation via repeated p? Use single p wrapping ~500 lines
body_html = f'<p class="c" id="wrap">{paras}</p>'
cand_js = """<script>
addEventListener('load', async()=>{
 await document.fonts.ready;
 const out=[];
 const root=document.getElementById('wrap');
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 let tn; while((tn=walker.nextNode())){
  const data=tn.data; const len=data.length;
  let start=0, lastY=null, firstRect=null;
  for(let i=0;i<len;i++){
   const r=document.createRange();r.setStart(tn,i);r.setEnd(tn,i+1);
   const rects=[...r.getClientRects()];
   if(!rects.length) continue;
   const q=rects[0];
   if(lastY===null||Math.abs(q.y-lastY)>0.01){
    if(lastY!==null && i>start){
     const line=data.slice(start,i);
     if(line.trim().length) out.push([firstRect[0],firstRect[1],firstRect[2],firstRect[3],line]);
    }
    start=i; lastY=q.y; firstRect=[q.x,q.y,q.width,q.height];
   }
  }
  if(len>start){
   const line=data.slice(start);
   if(line.trim().length&&firstRect) out.push([firstRect[0],firstRect[1],firstRect[2],firstRect[3],line]);
  }
 }
 const pre=document.createElement('pre');pre.id='info';pre.textContent=JSON.stringify(out);document.body.append(pre);
});
</script>"""
cand = f'<!doctype html><html><head><meta charset="utf-8">{cand_css}</head><body>{body_html}{cand_js}</body></html>'
(work / "cand.html").write_text(cand)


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
        timeout=180,
    )


r = run(
    [
        "--window-size=1280,14000",
        "--virtual-time-budget=3000",
        "--dump-dom",
        (work / "cand.html").as_uri(),
    ]
)
m = re.search(r'<pre id="info">(.*?)</pre>', r.stdout, re.S)
print("dump rc", r.returncode, "pre", bool(m), "stderr", r.stderr[-200:])
assert m
rects = json.loads(H.unescape(m.group(1)))
print("rects", len(rects), rects[:3], rects[-2:])
page_h = int(rects[-1][1]) + 100
r = run(
    [
        f"--window-size=1280,{page_h}",
        "--virtual-time-budget=3000",
        f"--screenshot={work / 'cand.png'}",
        (work / "cand.html").as_uri(),
    ]
)
print("cand shot", r.returncode, r.stderr[-150:])

ref_css = """<style>
html,body{margin:0;padding:0;width:1280px;height:__H__px;background:#f8f8f8;overflow:visible;text-rendering:optimizeLegibility}
[data-source-glyph]{position:absolute;left:0;top:0;width:max-content;white-space:normal;font-kerning:normal;font-variant-ligatures:normal;font-synthesis:none;letter-spacing:normal;word-spacing:0px;text-transform:none;text-shadow:none;text-rendering:optimizeLegibility;direction:ltr;writing-mode:horizontal-tb;line-height:normal}
i{display:inline-block;width:0;height:0;padding:0;margin:0;vertical-align:baseline}
</style>"""
ref_css = ref_css.replace("__H__", str(page_h))
spans = []
targets = [[r[0], r[1]] for r in rects]
for rct, target in zip(rects, targets):
    line_text = rct[4]
    text_esc = H.escape(line_text.rstrip())
    trail = len(line_text) - len(line_text.rstrip())
    trail_html = f'<span style="color:transparent;text-decoration:none;white-space:normal">{" " * max(1, trail)}</span>' if line_text.endswith(" ") else ""
    spans.append(
        f"""<span data-source-glyph data-target="{json.dumps(target)}" style="font-family:Src;font-size:16.0px;font-weight:400;font-style:normal;color:#1a1a1a;white-space:normal;overflow-wrap:break-word;word-break:normal;hyphens:auto;line-height:25.6px;"><span style="background:transparent;">{text_esc}</span>{trail_html}<i></i></span>"""
    )
ref_js = """<script>
addEventListener('load', async()=>{
 await document.fonts.ready;
 for(const e of document.querySelectorAll('[data-source-glyph]')){
  const t=JSON.parse(e.getAttribute('data-target'));
  const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);const first=w.nextNode();
  const r=document.createRange();r.setStart(first,0);r.setEnd(first,1);const b=r.getBoundingClientRect();
  e.style.left=(t[0]-b.x)+'px';e.style.top=(t[1]-b.y)+'px';
 }
});
</script>"""
C = np.array(Image.open(work / "cand.png").convert("RGB")).astype(int)
print("shapes", C.shape)
dummy = '<div style="position:absolute;left:0px;top:0px;width:1px;height:1px;background:#1f6f8b"></div>'
for variant, prefix, suffix in [
    ("plain", "", ""),
    ("bg_before", dummy * 3133, ""),
    ("bg_after", "", dummy * 3133),
]:
    ref = f'<!doctype html><html><head><meta charset="utf-8">{ref_css}<script>globalThis.__native_source_font_buffers=[];</script></head><body>{prefix}{"".join(spans)}{suffix}{ref_js}</body></html>'
    (work / f"ref-{variant}.html").write_text(ref)
    r = run(
        [
            f"--window-size=1280,{page_h}",
            "--virtual-time-budget=5000",
            f"--screenshot={work / f'ref-{variant}.png'}",
            (work / f"ref-{variant}.html").as_uri(),
        ]
    )
    print(variant, "shot", r.returncode, r.stderr[-100:])
    R = np.array(Image.open(work / f"ref-{variant}.png").convert("RGB")).astype(int)
    stats = collections.defaultdict(collections.Counter)
    for rct, target in zip(rects, targets):
        x, y, w, h = rct[:4]
        yy = int(y)
        x0 = max(0, int(x) - 2)
        x1 = min(C.shape[1], int(x + 700))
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
        stats[int(y // 2000) * 2000][k] += 1
    print("VARIANT", variant)
    for b in sorted(k for k in stats if isinstance(k, int)):
        print(" ", b, dict(stats[b]))
