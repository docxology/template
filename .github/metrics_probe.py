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



def launch():
    profile = Path(tempfile.mkdtemp())
    port_file = profile / "DevToolsActivePort"
    proc = subprocess.Popen([chrome,"--headless=new","--disable-gpu","--no-first-run","--disable-background-networking","--disable-extensions","--disable-sync","--remote-debugging-port=0","--hide-scrollbars",f"--user-data-dir={profile}","about:blank"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    for _ in range(300):
        if port_file.exists() and port_file.read_text().strip(): break
        time.sleep(0.1)
    lines=port_file.read_text().splitlines(); port=lines[0]; ws_path=lines[1] if len(lines)>1 else "/devtools/browser"
    cdp=CDP(f"ws://127.0.0.1:{port}{ws_path}")
    target=cdp.call("Target.createTarget",{"url":"about:blank"})["targetId"]
    session=cdp.call("Target.attachToTarget",{"targetId":target,"flatten":True})["sessionId"]
    cdp.call("Page.enable",session=session)
    cdp.call("Emulation.setDeviceMetricsOverride",{"width":1280,"height":900,"deviceScaleFactor":1,"mobile":False},session=session)
    cdp.call("Emulation.setScrollbarsHidden",{"hidden":True},session=session)
    return profile,proc,cdp,session

def wait_ref(cdp,session):
    deadline=time.time()+120
    while time.time()<deadline:
        res=cdp.call("Runtime.evaluate",{"expression":"document.querySelector('#native-browser-observation')?.textContent||null","returnByValue":True},session=session)
        if res.get("result",{}).get("value"): return True
        time.sleep(0.2)
    return False

def wait_cand(cdp,session):
    deadline=time.time()+120
    while time.time()<deadline:
        expr="(()=>{if(document.readyState!=='complete')return null;if(!window.__m){window.__m=true;window.__p=(async()=>{if(window.templateSourceFontsPromise)await window.templateSourceFontsPromise;if(window.MathJax&&MathJax.startup&&MathJax.startup.promise)await MathJax.startup.promise;await document.fonts.ready;})();window.__p.then(()=>window.__ready=true).catch(e=>window.__err=String(e));return null;}return window.__ready?'ready':(window.__err||null);})()"
        res=cdp.call("Runtime.evaluate",{"expression":expr,"returnByValue":True},session=session)
        if res.get("result",{}).get("value")=="ready": return True
        time.sleep(0.2)
    return False

profile,proc,cdp,session=launch()
try:
    cdp.call("Page.navigate",{"url":ref_path.as_uri()},session=session)
    print("ref ready",wait_ref(cdp,session),flush=True)
    time.sleep(1)
    js="""(()=>{const out=[];for(const t of ['[260, 55805.96875]','[260, 9410.96875]','[260, 8375.53125]','[260, 9569.71875]']){const e=[...document.querySelectorAll('[data-source-glyph]')].find(x=>x.getAttribute('data-target')===t);if(!e){out.push([t,'missing']);continue;}const top=e.style.top,left=e.style.left;const er=e.getBoundingClientRect();const tn=document.createTreeWalker(e,NodeFilter.SHOW_TEXT).nextNode();const r=document.createRange();r.setStart(tn,0);r.setEnd(tn,1);const b=r.getBoundingClientRect();const i=e.querySelector('i').getBoundingClientRect();const cs=getComputedStyle(e);out.push({t,top,left,er:[er.x,er.y,er.width,er.height],range:[b.x,b.y,b.width,b.height],marker:i.y,lh:cs.lineHeight,fs:cs.fontSize,font:cs.fontFamily});}return JSON.stringify(out);})()"""
    res=cdp.call("Runtime.evaluate",{"expression":js,"returnByValue":True},session=session)
    print("REFMETRICS",res.get("result",{}).get("value"),flush=True)
    cdp.call("Page.navigate",{"url":cand_path.as_uri()},session=session)
    print("cand ready",wait_cand(cdp,session),flush=True)
    time.sleep(1)
    js2="""(()=>{const out=[];for(const q of ['The selected evaluation gate terms','The value is descriptive','The formal layer is generated','The test suite rejects equal']){const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let t;while((t=w.nextNode())){if(t.data.includes(q))break;}if(!t){out.push([q,'missing']);continue;}const idx=t.data.indexOf(q);const r=document.createRange();r.setStart(t,idx);r.setEnd(t,idx+1);const b=r.getBoundingClientRect();const el=t.parentElement;const p=el.closest('p');const pr=p.getBoundingClientRect();const cs=getComputedStyle(el);const pcs=getComputedStyle(p);out.push({q,range:[b.x,b.y,b.width,b.height],p:[pr.x,pr.y,pr.width,pr.height],lh:cs.lineHeight,plh:pcs.lineHeight,fs:cs.fontSize,font:cs.fontFamily,weight:cs.fontWeight,elTag:el.tagName,pTag:p.tagName});}return JSON.stringify(out);})()"""
    res=cdp.call("Runtime.evaluate",{"expression":js2,"returnByValue":True},session=session)
    print("CANDMETRICS",res.get("result",{}).get("value"),flush=True)
finally:
    try: cdp.call("Browser.close")
    except Exception: pass
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill()
