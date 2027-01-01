import http.server,threading,functools,json
from playwright.sync_api import sync_playwright
H=functools.partial(http.server.SimpleHTTPRequestHandler,directory='.'); H.log_message=lambda *a:None
S=http.server.ThreadingHTTPServer(('127.0.0.1',8765),H); threading.Thread(target=S.serve_forever,daemon=True).start()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox']); 
    for u,n in(('out/vacant_map/index.html','v'),('jc_housing_map.html','h')):
        pg=b.new_page(viewport={'width':1400,'height':1000}); E=[]; pg.on('pageerror',lambda e:E.append(str(e)[:200])); pg.route('**fonts*',lambda r:r.abort())
        pg.goto('http://127.0.0.1:8765/'+u); pg.wait_for_timeout(3500); print(n,E,len(pg.inner_text('body')))
        if n=='v':
            r=pg.evaluate("()=>{const r=[...document.querySelectorAll('tbody tr')].filter(t=>t.innerText.includes('Individual owner')); r[0]&&r[0].click(); return [r.length, r[0]&&r[0].innerText]}"); print(r); pg.wait_for_timeout(500)
        pg.screenshot(path=f'/tmp/browser_test_{n}.png'); print(E)
    b.close()
