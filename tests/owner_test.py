import sys, os, tempfile, subprocess, time, json, urllib.request, urllib.error, http.cookiejar, socket
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 env=dict(os.environ,WORKSPACE_DB=str(Path(tmp)/'test.sqlite3'))
 def setup(reset=False):subprocess.run([sys.executable,'-c',f"import server;server.configure_owner('owner','Example-password-123',{reset})"],cwd=root,env=env,check=True)
 setup()
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 origin=f'http://127.0.0.1:{port}';server=subprocess.Popen([sys.executable,'server.py','--port',str(port)],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
 def request(path,method='GET',data=None,expected=200,header_origin=origin):
  req=urllib.request.Request(origin+path,data=json.dumps(data).encode() if data is not None else None,method=method,headers={'Origin':header_origin,'Content-Type':'application/json'})
  try:r=client.open(req,timeout=3)
  except urllib.error.HTTPError as e:r=e
  with r:assert r.code==expected,(path,r.code,expected);return json.loads(r.read())
 try:
  for _ in range(40):
   try:request('/health');break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('Server unavailable')
  request('/api/state',expected=401);request('/api/state','PUT',{},401)
  request('/api/login','POST',{'username':'owner','password':'wrong'},401)
  time.sleep(2.1)
  creds={'username':'owner','password':'Example-password-123'}
  request('/api/login','POST',creds,403,'https://invalid.example');request('/api/login','POST',creds)
  assert request('/api/state')['revision']==0
  states={'CommerceFlow':{'bag':{},'wish':[],'orders':[]},'SpendPilot':{'items':[],'budgets':dict.fromkeys(['Food','Housing','Transport','Lifestyle','Other'],100)},'StockOps':{'items':[],'movements':[]}}
  state=states[root.name] if root.name in states else states[__import__('re').search(r'APP="(\w+)"',(root/'server.py').read_text()).group(1)]
  request('/api/state','PUT',{'revision':0,'state':state},403,'https://invalid.example');request('/api/state','PUT',{'revision':0,'state':state});assert request('/api/state')['state']==state
  request('/api/state','PUT',{'revision':0,'state':state},409);request('/api/state','PUT',{'revision':1,'state':{}},400)
  request('/api/logout','POST');request('/api/state',expected=401);time.sleep(2.1);request('/api/login','POST',creds);setup(True);request('/api/state',expected=401);time.sleep(2.1);request('/api/login','POST',creds);assert request('/api/state')['state']==state
  print('PASS: real HTTP login, unauthorized access rejection, origin checks, persistence, invalid input, conflict, logout, credential reset and session revocation')
 finally:server.terminate();server.wait()
