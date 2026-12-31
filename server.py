"""Local portfolio workspace: standard-library HTTP and SQLite, single-user."""
import argparse, json, math, sqlite3, os, hashlib, hmac, secrets, time, getpass, sys, threading
from http.cookies import SimpleCookie, CookieError
LOGIN_LOCK=threading.Lock()
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
APP="StockOps"
DB=Path(os.environ.get('WORKSPACE_DB',str(ROOT/'workspace.sqlite3')))

def check(ok):
    if not ok: raise ValueError('Invalid workspace data')
def num(v,lo=0,hi=100000000): return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi
def integer(v,lo=0,hi=1000000): return type(v) is int and lo<=v<=hi
def string(v,n=80): return isinstance(v,str) and 0<len(v.strip())<=n and len(v)<=n
def array(v): return isinstance(v,list) and len(v)<=10000
def validate(s):
    check(isinstance(s,dict))
    if APP.startswith('CommerceFlow'):
        prices=[4999,1499,3299,5999,1299,2499]
        check(set(s)=={'bag','wish','orders'} and isinstance(s['bag'],dict) and array(s['wish']) and array(s['orders']))
        check(all(k in list(map(str,range(6))) and integer(v,1) for k,v in s['bag'].items()))
        check(all(integer(i,0,5) for i in s['wish']) and len(set(s['wish']))==len(s['wish']))
        for o in s['orders']: check(string(o['id']) and integer(o['count'],1,6000000) and num(o['total'],1,36000000000))
    elif APP.startswith('SpendPilot'):
        cats={'Food','Housing','Transport','Lifestyle','Other'}
        check(set(s)=={'items','budgets'} and array(s['items']) and isinstance(s['budgets'],dict) and set(s['budgets'])==cats)
        check(all(num(v,1) for v in s['budgets'].values()))
        for x in s['items']: check(integer(x['id'],1,10**16) and string(x['name']) and num(x['amount'],.01) and ((x['type']=='Income' and x['category']=='Income') or (x['type']=='Expense' and x['category'] in cats)))
        check(len({x['id'] for x in s['items']})==len(s['items']))
    elif APP.startswith('StockOps'):
        check(set(s)=={'items','movements'} and array(s['items']) and array(s['movements']))
        for x in s['items']: check(string(x['sku'],30) and string(x['name']) and string(x['category'],40) and integer(x['stock']) and integer(x['target'],1) and num(x['cost'],0,10000000))
        skus={x['sku'] for x in s['items']};check(len(skus)==len(s['items']))
        for x in s['movements']: check(x['sku'] in skus and integer(x['delta'],-1000000,1000000) and x['delta']!=0 and integer(x['balance']) and string(x['date']))
    else: raise ValueError('Unknown application')

def connect():
    c=sqlite3.connect(DB,timeout=10);c.execute('CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, state TEXT)');c.execute('INSERT OR IGNORE INTO workspace VALUES (1,0,NULL)');c.commit();return c

def password_hash(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=16384,r=8,p=1).hex()
def auth_db():
    c=connect();c.execute('CREATE TABLE IF NOT EXISTS owner (id INTEGER PRIMARY KEY CHECK(id=1), username TEXT NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL)');c.execute('CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)');c.commit();return c
def configure_owner(username,password,reset=False):
    if not string(username,80) or len(password)<12 or len(password)>256: raise ValueError('Username required; password must contain 12-256 characters')
    salt=secrets.token_bytes(16)
    with auth_db() as c:
        if reset: c.execute('DELETE FROM sessions');c.execute('DELETE FROM owner')
        c.execute('INSERT INTO owner VALUES (1,?,?,?)',(username,salt.hex(),password_hash(password,salt)))
def session_digest(token): return hashlib.sha256(token.encode()).hexdigest()

class Handler(BaseHTTPRequestHandler):
    def authenticated(self):
        try:
            cookie=SimpleCookie(self.headers.get('Cookie',''));token=cookie['workspace_session'].value
            with auth_db() as c: return c.execute('SELECT 1 FROM sessions WHERE digest=? AND expires>?',(session_digest(token),int(time.time()))).fetchone() is not None
        except (KeyError, CookieError): return False
    def origin_ok(self):
        host=self.headers.get('Host','');return self.headers.get('Origin') in ('http://'+host,'https://'+host)
    def do_POST(self):
        if not self.origin_ok(): return self.send(403,{'error':'Origin rejected'})
        if self.path=='/api/logout':
            try:
                token=SimpleCookie(self.headers.get('Cookie',''))['workspace_session'].value
                with auth_db() as c:c.execute('DELETE FROM sessions WHERE digest=?',(session_digest(token),))
            except (KeyError,CookieError):pass
            return self.send(200,{'ok':True},cookie='workspace_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
        if self.path!='/api/login':return self.send(404,{'error':'Not found'})
        try:
            n=int(self.headers.get('Content-Length','0'));check(0<n<=4096 and self.headers.get_content_type()=='application/json');data=json.loads(self.rfile.read(n));u,p=data['username'],data['password'];check(string(u,80) and isinstance(p,str) and len(p)<=256)
        except (ValueError,TypeError,KeyError,AttributeError):return self.send(400,{'error':'Invalid login request'})
        with auth_db() as c:
            row=c.execute('SELECT username,salt,digest FROM owner WHERE id=1').fetchone()
            if not row:return self.send(503,{'error':'Owner must run init-owner in terminal first'})
            # Serialize login attempts and apply a process-wide cooldown.
            with LOGIN_LOCK:
                now=time.monotonic()
                if now<Handler.next_login:return self.send(429,{'error':'Try again in a few seconds'})
                Handler.next_login=now+2
                valid=hmac.compare_digest(password_hash(p,bytes.fromhex(row[1])),row[2]) and hmac.compare_digest(u.encode(),row[0].encode())
            if not valid:return self.send(401,{'error':'Invalid credentials'})
            token=secrets.token_urlsafe(32);c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),));c.execute('INSERT INTO sessions VALUES (?,?)',(session_digest(token),int(time.time())+43200))
        return self.send(200,{'ok':True},cookie='workspace_session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200'+('; Secure' if os.environ.get('WORKSPACE_SECURE_COOKIE')=='1' else ''))
    next_login=0

    def send(self,status,data,kind='application/json',cookie=None):
        if isinstance(data,dict):data=json.dumps(data,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/health':return self.send(200,{'status':'ok'})
        if path=='/login':return self.send(200,(ROOT/'login.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/state':
            if not self.authenticated():return self.send(401,{'error':'Sign in required'})
            with connect() as c:r,s=c.execute('SELECT revision,state FROM workspace WHERE id=1').fetchone()
            return self.send(200,{'revision':r,'state':json.loads(s) if s else None})
        assets={'/':'index.html','/demo/':'demo/index.html','/demo/index.html':'demo/index.html','/demo/app.js':'demo/app.js','/demo/common.js':'demo/common.js','/demo/style.css':'demo/style.css'}
        if path not in assets:return self.send(404,{'error':'Not found'})
        f=ROOT/assets[path];kind={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8'}[f.suffix];self.send(200,f.read_bytes(),kind)
    def do_PUT(self):
        if self.path!='/api/state':return self.send(404,{'error':'Not found'})
        if not self.authenticated():return self.send(401,{'error':'Sign in required'})
        if not self.origin_ok():return self.send(403,{'error':'Origin rejected'})
        try:
            check(self.headers.get_content_type()=='application/json');n=int(self.headers.get('Content-Length','0'));check(0<n<=2000000);data=json.loads(self.rfile.read(n));check(integer(data['revision'],0,10**12));validate(data['state']);payload=json.dumps(data['state'],allow_nan=False)
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError):return self.send(400,{'error':'Invalid data'})
        with connect() as c:
            cur=c.execute('UPDATE workspace SET revision=revision+1,state=? WHERE id=1 AND revision=?',(payload,data['revision']))
            if cur.rowcount!=1:return self.send(409,{'error':'Revision conflict; reload workspace'})
        self.send(200,{'revision':data['revision']+1})
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1] in ('init-owner','reset-owner'):
        username=input('Owner username: ').strip();password=getpass.getpass('Owner password (12+ characters): ');confirmation=getpass.getpass('Confirm password: ')
        if password!=confirmation:sys.exit('Passwords do not match')
        try:configure_owner(username,password,sys.argv[1]=='reset-owner')
        except (ValueError,sqlite3.IntegrityError) as e:sys.exit('Owner setup failed: '+str(e))
        print('Owner configured.');sys.exit(0)
    parser=argparse.ArgumentParser();parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=8000);args=parser.parse_args();print(f'Workspace: http://127.0.0.1:{args.port}',flush=True);ThreadingHTTPServer((args.host,args.port),Handler).serve_forever()
