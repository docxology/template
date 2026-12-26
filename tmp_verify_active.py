from __future__ import annotations
import base64, io, math, os, re, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint

root = Path.cwd(); chrome = os.environ["CHROME_EXECUTABLE_PATH"]; out = root / "projects/templates/template_active_inference/output"

def run_page(html_path, width, tile_y, clip_h, expr, wait_expr="document.readyState==='complete'", max_wait=20.0, extra_script=None):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); prof = td / "prof"; prof.mkdir(); err = open(td / "err.log", "wb")
        proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--remote-debugging-port=0", f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            port, route = _browser_endpoint(prof / "DevToolsActivePort", proc, time.monotonic() + 30, stderr_fd=err.fileno())
            client = DevTools(port, route, time.monotonic() + max_wait + 30)
            tid = client.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = client.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            client.call("Page.enable", session=session); client.call("Runtime.enable", session=session)
            client.call("Page.addScriptToEvaluateOnNewDocument", {"source": "window.__errs=[];addEventListener('error',e=>__errs.push(String(e.message||e.error||e)));addEventListener('unhandledrejection',e=>__errs.push(String(e.reason&&e.reason.stack||e.reason||e)));"}, session=session)
            client.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=session)
            client.call("Emulation.setScrollbarsHidden", {"hidden": True}, session=session)
            client.call("Page.navigate", {"url": html_path.as_uri()}, session=session)
            deadline = time.monotonic() + max_wait
            while time.monotonic() < deadline:
                r = client.call("Runtime.evaluate", {"expression": wait_expr, "returnByValue": True}, session=session)["result"]
                if r.get("value"): break
                time.sleep(0.2)
            else:
                st = client.call("Runtime.evaluate", {"expression": "JSON.stringify({ready:document.readyState,ver:window.MathJax?.version,startup:!!window.MathJax?.startup?.document,errs:window.__errs,scripts:[...document.scripts].map(s=>[s.src,s.readyState])})", "returnByValue": True}, session=session)["result"].get("value")
                print("WAIT_TIMEOUT state", st, flush=True)
            time.sleep(0.5)
            val = client.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, session=session)["result"]["value"]
            imres = client.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True, "clip": {"x": 0, "y": tile_y, "width": width, "height": clip_h, "scale": 1}}, session=session)
            shot = Image.open(io.BytesIO(base64.b64decode(imres["data"]))).convert("RGB")
            return val, shot
        finally:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close()

with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "web").mkdir(); os.symlink(out / "figures", td / "figures"); os.symlink(out / "web" / "assets", td / "web" / "assets"); shutil.copy(out / "web" / "favicon.ico", td / "web" / "favicon.ico")
    original = (out / "web" / "index.html").read_text()
    no_scripts = re.sub(r"<script\b[^>]*>.*?</script>", "", original, flags=re.S)
    # variant A: only source-web-fonts script
    fonts_html = no_scripts.replace("</head>", '<script data-template-source-font-loader src="assets/source-web-fonts.js"></script></head>')
    fp = td / "web" / "fonts.html"; fp.write_text(fonts_html)
    # variant B: original with local mjx.js, no integrity
    mjx = original.replace("https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js", "mjx.js")
    mjx = mjx.replace(' integrity="sha384-2BWc4dVaHADUocwKrUrK9u3iDwHxVMKXWEcoRmUkXYSFKhAsgVAYClu9ydNuo5Oz" crossorigin="anonymous"', "")
    (td / "web" / "mjx.js").write_text(Path("/tmp/mjx.js").read_text())
    mp = td / "web" / "mjx.html"; mp.write_text(mjx)
    expr = '''(()=>{const img=[...document.images].find(i=>i.getAttribute('src')==='../figures/si_tmaze_actions.png'&&i.getAttribute('alt')==='');const r=img.getBoundingClientRect();return {box:[r.x,r.y+scrollY,r.width,r.height],docH:document.documentElement.scrollHeight,mj:window.MathJax?.startup?.document?.math?.length||0,ver:window.MathJax?.version||null,errs:window.__errs||[]};})()'''
    fval, fshot = run_page(fp, 1280, 64000, 16000, expr, "document.readyState==='complete' && !!window.templateSourceFontsPromise", max_wait=15)
    print("fonts_val", fval, flush=True)
    mval, mshot = run_page(mp, 1280, 64000, 16000, expr, "document.readyState==='complete' && (window.MathJax?.startup?.document?.math?.length||0)>0", max_wait=20)
    print("mj_val", mval, flush=True)
    # baseline no scripts
    bp = td / "web" / "base.html"; bp.write_text(no_scripts)
    bval, bshot = run_page(bp, 1280, 64000, 16000, expr, max_wait=10)
    def crop(shot, val, tile=64000):
        x,y,w,h=val["box"]; left=math.floor(x+0.5); top=math.floor(y+0.5)-tile; cw=math.floor(x+w+0.5)-left; ch=math.floor(y+h+0.5)-math.floor(y+0.5)
        return shot.crop((left,top,left+cw,top+ch))
    bcrop = crop(bshot,bval)
    for name, shot, val in [("fonts",fshot,fval),("mj",mshot,mval)]:
        try:
            c = crop(shot,val)
            diff = ImageChops.difference(bcrop,c)
            changed = sum(ImageChops.lighter(diff.split()[0], ImageChops.lighter(diff.split()[1], diff.split()[2])).histogram()[3:])
            print(name,"vs_base_changed",changed,"max",max(hi for lo,hi in diff.getextrema()),flush=True)
        except Exception as e:
            print(name,"crop err",e,flush=True)
