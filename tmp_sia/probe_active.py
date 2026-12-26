
from __future__ import annotations
import base64, gzip, io, json, os, re, signal, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from PIL import Image, ImageChops
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
chrome=os.environ['CHROME_EXECUTABLE_PATH']; root=Path.cwd(); base=root/'tmp_sia'
expected=Image.open(base/'active1280_expected.png').convert('RGB')
box=(258,10622,365,10646)
source=gzip.decompress((base/'active1280_source.html.gz').read_bytes()).decode()
orig=source.replace('src="assets/mathjax-4.0.0/mathjax/tex-chtml.js" integrity="sha384-2BWc4dVaHADUocwKrUrK9u3iDwHxVMKXWEcoRmUkXYSFKhAsgVAYClu9ydNuo5Oz" crossorigin="anonymous"','src="https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js"')
orig=orig.replace('paths: {mathjax: "assets/mathjax-4.0.0/mathjax"}','paths: {mathjax: "https://cdn.jsdelivr.net/npm/mathjax@4.0.0"}').replace('fontURL: "assets/mathjax-4.0.0/newcm/chtml/woff2"','fontURL: "https://cdn.jsdelivr.net/npm/@mathjax/mathjax-newcm-font@4.0.0/chtml/woff2"').replace('dynamicPrefix: "../newcm/chtml/dynamic"','dynamicPrefix: "https://cdn.jsdelivr.net/npm/@mathjax/mathjax-newcm-font@4.0.0/chtml/dynamic"')
assert 'assets/mathjax-4.0.0' not in orig
no_tops=re.sub(r' data-source-tops="[^"]*"','',orig)
class H(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
def run(label, html):
    with tempfile.TemporaryDirectory() as td:
        td=Path(td); (td/'p.html').write_text(html)
        srv=ThreadingHTTPServer(('127.0.0.1',0),partial(H,directory=str(td))); threading.Thread(target=srv.serve_forever,daemon=True).start(); port=srv.server_port
        prof=td/'prof'; prof.mkdir(); err=open(td/'err','wb')
        proc=subprocess.Popen([chrome,'--headless=new','--disable-gpu','--no-first-run','--disable-extensions','--remote-debugging-port=0',f'--user-data-dir={prof}','about:blank'],stdout=subprocess.DEVNULL,stderr=err,start_new_session=True)
        try:
            p,route=_browser_endpoint(prof/'DevToolsActivePort',proc,time.monotonic()+30,stderr_fd=err.fileno())
            c=DevTools(p,route,time.monotonic()+180); tid=c.call('Target.createTarget',{'url':'about:blank'})['targetId']; session=c.call('Target.attachToTarget',{'targetId':tid,'flatten':True})['sessionId']
            c.call('Page.enable',session=session); c.call('Runtime.enable',session=session)
            c.call('Emulation.setDeviceMetricsOverride',{'width':1280,'height':900,'deviceScaleFactor':1,'mobile':False},session=session)
            c.call('Emulation.setScrollbarsHidden',{'hidden':True},session=session)
            c.call('Page.addScriptToEvaluateOnNewDocument',{'source':(base/'observer.js').read_text()},session=session)
            c.call('Page.navigate',{'url':f'http://127.0.0.1:{port}/p.html'},session=session)
            v=None
            for i in range(90):
                time.sleep(1); v=c.call('Runtime.evaluate',{'expression':"document.querySelector('#native-browser-observation')?.textContent||''",'returnByValue':True},session=session)['result'].get('value')
                if v: break
            print(label,'obs',bool(v),'wait',i,flush=True)
            if not v:
                print('errs',c.call('Runtime.evaluate',{'expression':'JSON.stringify({ready:document.readyState,e:window.__errs})','returnByValue':True},session=session)['result'].get('value'),flush=True); return
            dom=json.loads(v)
            for row in dom['text']:
                if row.get('text','').startswith('Figure 4: GNN'):
                    print(label,'BOX',row['segments'][0]['box'],'baseline',row['segments'][0]['baseline'],flush=True)
                    break
            time.sleep(1)
            im=c.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':{'x':0,'y':0,'width':1280,'height':16000,'scale':1}},session=session)
            shot=Image.open(io.BytesIO(base64.b64decode(im['data']))).convert('RGB')
            crop=shot.crop(box)
            diff=ImageChops.difference(crop,expected); changed=sum(ImageChops.lighter(diff.split()[0],ImageChops.lighter(diff.split()[1],diff.split()[2])).histogram()[3:])
            print(label,'DIFF',changed,'max',max(h for l,h in diff.getextrema()),flush=True)
        finally:
            try: os.killpg(proc.pid,signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close(); srv.shutdown()
run('tops',orig); run('notops',no_tops)
