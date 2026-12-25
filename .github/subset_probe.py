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
head = html_orig[:html_orig.find('<body')]
main_start = html_orig.find('<main')
main_end = html_orig.find('</main>')
body_main = html_orig[main_start:main_end]
target_m = re.search(r'<p>The selected evaluation gate terms.*?</p>', body_main, re.S)
assert target_m, 'target p missing'
target_p = target_m.group(0)
prefix = body_main[:target_m.start()]
def page_with(main_prefix):
    return head + '<body>' + main_prefix + target_p + '</main></body></html>'
def strip_anchors_in(text, transform=None):
    def repl(m):
        inner = m.group(2)
        return inner
    return re.sub(r'(<a\b[^>]*>)(.*?)(</a>)', lambda m: m.group(2), text, flags=re.S)
tables = list(re.finditer(r'<div class="table-scroll".*?</div>', prefix, re.S))
print('tables found', len(tables), flush=True)
# helper replace table substrings
def modify_tables(text, keep_fn):
    out = []; last = 0
    for i, m in enumerate(re.finditer(r'<div class="table-scroll".*?</div>', text, re.S)):
        out.append(text[last:m.start()])
        chunk = m.group(0)
        out.append(keep_fn(i, chunk))
        last = m.end()
    out.append(text[last:])
    return ''.join(out)
variants['prefix_full'] = (page_with(prefix), "")
variants['no_table1'] = (page_with(modify_tables(prefix, lambda i,c: '' if i==1 else c)), "")
variants['no_table_anchors'] = (page_with(modify_tables(prefix, lambda i,c: re.sub(r'</?a\b[^>]*>', '', c))), "")
variants['no_eq_anchors'] = (page_with(re.sub(r'<a\b(?=[^>]*href="#eq:)[^>]*>.*?</a>', lambda m: re.sub(r'</?a\b[^>]*>', '', m.group(0)), prefix, flags=re.S)), "")
variants['no_external_anchors'] = (page_with(re.sub(r'<a\b(?=[^>]*href="http)[^>]*>.*?</a>', lambda m: re.sub(r'</?a\b[^>]*>', '', m.group(0)), prefix, flags=re.S)), "")
variants['no_figure_link_anchors'] = (page_with(re.sub(r'<a\b(?=[^>]*class="figure-full-size-link")[^>]*>.*?</a>', lambda m: re.sub(r'</?a\b[^>]*>', '', m.group(0)), prefix, flags=re.S)), "")
variants['no_anchor_tags'] = (page_with(re.sub(r'</?a\b[^>]*>', '', prefix)), "")
variants['css_table_overflow_visible'] = (page_with(prefix), "const st=document.createElement('style');st.textContent='.table-scroll{overflow:visible !important}';document.head.append(st);")
variants['css_no_link_decoration'] = (page_with(prefix), "const st=document.createElement('style');st.textContent='a{text-decoration:none !important}';document.head.append(st);")
variants['css_table_position_relative'] = (page_with(prefix), "const st=document.createElement('style');st.textContent='.table-scroll{position:relative}';document.head.append(st);")
variants['remove_tabindex_tables'] = (page_with(prefix), "document.querySelectorAll('.table-scroll').forEach(e=>e.removeAttribute('tabindex'));")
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
                      return JSON.stringify({x:b.x,y:b.y,w:b.width,h:b.height,ptop:pr&&pr.y,mtop:mr&&mr.y,lh:cs.lineHeight,fs:cs.fontSize,bodyPad:getComputedStyle(document.body).paddingTop,scrollY:window.scrollY,resid:[...document.querySelectorAll('mjx-container')].reduce((a,c)=>{const r=c.getBoundingClientRect();return a+(Math.round(r.y)-r.y);},0),mjys:[...document.querySelectorAll('mjx-container')].map(c=>{const r=c.getBoundingClientRect();return [r.y,Math.round(r.y)-r.y];}),ncent:document.querySelectorAll('mjx-container').length,possums:(()=>{let all=0,before=0,nall=0,nbefore=0,over=0,nover=0;const tp=p;for(const e of document.querySelectorAll('*')){const cs=getComputedStyle(e);const b=e.getBoundingClientRect();if(cs.position!=='static'){const r=Math.round(b.y)-b.y;all+=r;nall++;if(e.compareDocumentPosition(tp)&Node.DOCUMENT_POSITION_FOLLOWING){before+=r;nbefore++;}}if(cs.overflowX!=='visible'||cs.overflowY!=='visible'){if(e.compareDocumentPosition(tp)&Node.DOCUMENT_POSITION_FOLLOWING){over+=Math.round(b.y)-b.y;nover++;}}}return [all,before,nall,nbefore,over,nover];})(),probeEq:(()=>{const e=document.querySelector('[data-probe-eq]');if(!e)return null;const b=e.getBoundingClientRect();const c=e.querySelector('mjx-container');const cs=c?getComputedStyle(c):null;return {box:[b.x,b.y,b.width,b.height],cbox:c?(()=>{const q=c.getBoundingClientRect();return [q.x,q.y,q.width,q.height];})():null,ov:cs&&[cs.overflowX,cs.overflowY,cs.display],html:e.outerHTML.slice(0,160),ht:e.outerHTML.length,mjc:e.querySelectorAll('mjx-c').length};})()});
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
        cdp.call("Runtime.evaluate", {"expression": "document.body.style.paddingTop=''; new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))", "awaitPromise": True}, session=session)
        for desired in [0.0, 0.5]:
            cdp.call("Runtime.evaluate", {"expression": "document.body.style.paddingTop=''; new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))", "awaitPromise": True}, session=session)
            data = measure()
            if "error" in data:
                print(name, desired, data, flush=True)
                break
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
            x = data["x"]; y = data["y"]
            cy = max(0, math.floor(y) - 4)
            metrics = cdp.call("Page.getLayoutMetrics", session=session)
            doc_h = int(metrics["cssContentSize"]["height"])
            total_height = max(900, doc_h)
            if total_height <= 16000:
                tile_y = 0; tile_h = total_height
            else:
                tile_y = (int(cy // 16000)) * 16000
                tile_h = min(16000, total_height - tile_y)
            shot = cdp.call(
                "Page.captureScreenshot",
                {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": 1280, "height": tile_h, "scale": 1}},
                session=session,
            )
            with Image.open(BytesIO(base64.b64decode(shot["data"]))) as tile_im:
                lx = max(0, int(x)); top_in_tile = cy - tile_y
                crop = tile_im.convert("RGB").crop((lx, top_in_tile, min(1280, lx + 30), min(tile_im.height, top_in_tile + 28)))
                sub = np.array(crop).astype(int)
            mask = np.abs(sub - 248).max(axis=2) > 2
            rows = [i for i in range(mask.shape[0]) if mask[i].any()]
            top = (rows[0] + cy) if rows else None
            exp_top = math.floor(y) + 2 + (1 if (y % 1) >= 0.5 else 0)
            delta_top = (top - exp_top) if top is not None else None
            print(
                "RESULT", name, "desired", desired, "yfrac", round(y % 1, 5),
                "actual_top", top, "exp_top", exp_top, "delta", delta_top,
                "MATCH" if delta_top == 0 else "SHIFT",
                "resid", round(data.get("resid", 0), 5), "ncent", data.get("ncent"),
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
