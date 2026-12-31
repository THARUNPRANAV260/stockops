import os, sys, tempfile, subprocess, time, urllib.request, json
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 env=dict(os.environ,WORKSPACE_DB=str(Path(tmp)/'test.sqlite3'))
 subprocess.run([sys.executable,'-c',"import server; server.configure_owner('test-owner','Test-password-123')"],cwd=root,env=env,check=True)
 server=subprocess.Popen([sys.executable,'server.py','--port','8765'],cwd=root,env=env)
 try:
  for _ in range(50):
   try:
    urllib.request.urlopen('http://127.0.0.1:8765/health',timeout=1);break
   except OSError:time.sleep(.2)
  else:raise RuntimeError('Server unavailable')
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"));page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('http://127.0.0.1:8765/login');page.locator('[name=username]').fill('test-owner');page.locator('[name=password]').fill('Test-password-123');page.locator('button').click();page.wait_for_function("document.querySelector('#connection')?.textContent.includes('saved')")
   def nav(name):page.locator(f'[data-view="{name}"]').click()
   nav('Movements');page.locator('[name=quantity]').fill('3');page.locator('#move button').click();expected=lambda s:len(s['movements'])==1
   page.wait_for_function("document.querySelector('#connection').textContent.includes('saved')")
   state=page.request.get('http://127.0.0.1:8765/api/state').json();assert expected(state['state'])
   page.reload();page.wait_for_function("document.querySelector('#connection').textContent.includes('connected')");nav('Insights');assert not errors,errors
   page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1');browser.close()
 finally:
  server.terminate();server.wait()
