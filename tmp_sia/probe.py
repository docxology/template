from __future__ import annotations
import base64, io, json, os, signal, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path.cwd()))
from infrastructure.reporting.native_format_browser_driver import DevTools, _browser_endpoint
chrome=os.environ['CHROME_EXECUTABLE_PATH']; root=Path.cwd(); base=root/'tmp_sia'
class H(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
def run(name):
    with tempfile.TemporaryDirectory() as td:
        td=Path(td); (td/name).write_bytes((base/name).read_bytes())
        srv=ThreadingHTTPServer(('127.0.0.1',0),partial(H,directory=str(td))); threading.Thread(target=srv.serve_forever,daemon=True).start(); port=srv.server_port
        prof=td/'prof'; prof.mkdir(); err=open(td/'err','wb')
        proc=subprocess.Popen([chrome,'--headless=new','--disable-gpu','--no-first-run','--disable-extensions','--remote-debugging-port=0',f'--user-data-dir={prof}','about:blank'],stdout=subprocess.DEVNULL,stderr=err,start_new_session=True)
        try:
            p,route=_browser_endpoint(prof/'DevToolsActivePort',proc,time.monotonic()+30,stderr_fd=err.fileno())
            c=DevTools(p,route,time.monotonic()+180)
            tid=c.call('Target.createTarget',{'url':'about:blank'})['targetId']; session=c.call('Target.attachToTarget',{'targetId':tid,'flatten':True})['sessionId']
            c.call('Page.enable',session=session); c.call('Runtime.enable',session=session)
            c.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':900,'deviceScaleFactor':1,'mobile':False},session=session)
            c.call('Emulation.setScrollbarsHidden',{'hidden':True},session=session)
            obs=(base/'observer.js').read_text()
            c.call('Page.addScriptToEvaluateOnNewDocument',{'source':obs},session=session)
            c.call('Page.navigate',{'url':f'http://127.0.0.1:{port}/{name}'},session=session)
            v=None
            for i in range(90):
                time.sleep(1)
                v=c.call('Runtime.evaluate',{'expression':"document.querySelector('#native-browser-observation')?.textContent||''",'returnByValue':True},session=session)['result'].get('value')
                if v: break
            print(name,'obs',bool(v),'wait',i,flush=True)
            if not v:
                print('errs',c.call('Runtime.evaluate',{'expression':'JSON.stringify({ready:document.readyState,mj:!!window.MathJax,err:window.__errs})','returnByValue':True},session=session)['result'].get('value'),flush=True); return
            dom=json.loads(v); print(name,'dom',dom['width'],dom['height'],'paint',dom.get('equationPaint',{}).get('errors'),flush=True)
            time.sleep(1)
            im=c.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':{'x':0,'y':0,'width':390,'height':5458,'scale':1}},session=session)
            img=Image.open(io.BytesIO(base64.b64decode(im['data']))).convert('RGB')
            print(name,'pixels',[img.getpixel((50,y)) for y in (1912,1913)],'size',img.size,flush=True)
            img.crop((45,1905,60,1920)).save(base/f'{name}.png')
        finally:
            try: os.killpg(proc.pid,signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close(); srv.shutdown()
run('source_orig.html'); run('source_clip.html')

def run_tiny():
    with tempfile.TemporaryDirectory() as td:
        td=Path(td); (td/'tiny.html').write_bytes((base/'tiny.html').read_bytes())
        srv=ThreadingHTTPServer(('127.0.0.1',0),partial(H,directory=str(td))); threading.Thread(target=srv.serve_forever,daemon=True).start(); port=srv.server_port
        prof=td/'prof'; prof.mkdir(); err=open(td/'err','wb')
        proc=subprocess.Popen([chrome,'--headless=new','--disable-gpu','--no-first-run','--disable-extensions','--remote-debugging-port=0',f'--user-data-dir={prof}','about:blank'],stdout=subprocess.DEVNULL,stderr=err,start_new_session=True)
        try:
            p,route=_browser_endpoint(prof/'DevToolsActivePort',proc,time.monotonic()+30,stderr_fd=err.fileno())
            c=DevTools(p,route,time.monotonic()+120); tid=c.call('Target.createTarget',{'url':'about:blank'})['targetId']; session=c.call('Target.attachToTarget',{'targetId':tid,'flatten':True})['sessionId']
            c.call('Page.enable',session=session); c.call('Runtime.enable',session=session)
            c.call('Emulation.setDeviceMetricsOverride',{'width':1280,'height':900,'deviceScaleFactor':1,'mobile':False},session=session)
            c.call('Page.addScriptToEvaluateOnNewDocument',{'source':(base/'observer.js').read_text()},session=session)
            c.call('Page.navigate',{'url':f'http://127.0.0.1:{port}/tiny.html'},session=session)
            v=None
            for i in range(30):
                time.sleep(0.5); v=c.call('Runtime.evaluate',{'expression':"document.querySelector('#native-browser-observation')?.textContent||''",'returnByValue':True},session=session)['result'].get('value')
                if v: break
            print('tiny obs',bool(v),flush=True)
            if v:
                dom=json.loads(v); print('TINY',json.dumps(dom['text']),flush=True)
        finally:
            try: os.killpg(proc.pid,signal.SIGKILL)
            except Exception: pass
            proc.wait(); err.close(); srv.shutdown()

run_tiny()
