"""Local Nginx + mock Node-RED test. Requires nginx/envsubst; no Docker or real credentials."""
import os, pathlib, subprocess, tempfile, threading, socket, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
root=pathlib.Path(__file__).resolve().parents[1]
secret='fake-test-token-123'
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def do_GET(self): self.respond()
 def do_POST(self): self.respond()
 def respond(self):
  if int(self.headers.get('Content-Length',0)): self.rfile.read(int(self.headers['Content-Length']))
  ok=self.headers.get('X-API-Key')==secret
  self.send_response(200 if ok else 401);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b'{"ok":true}' if ok else b'{"error":"Invalid API key"}')
srv=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=srv.serve_forever,daemon=True).start()
try:
 for mode in ('true','false'):
  with tempfile.TemporaryDirectory() as t:
   with socket.socket() as sock: sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
   rendered=subprocess.check_output(['envsubst','${API_KEY} ${WEB_AUTO_AUTH}'],input=(root/'docker/nginx/default.conf').read_bytes(),env={**os.environ,'API_KEY':secret,'WEB_AUTO_AUTH':mode}).decode()
   assert '$http_x_api_key' in rendered and '$request_uri' in rendered
   rendered=rendered.replace('listen 80;',f'listen 127.0.0.1:{port};').replace('/usr/share/nginx/html',str(root/'web_app')).replace('node-red:1880',f'127.0.0.1:{srv.server_port}')
   conf=pathlib.Path(t)/'nginx.conf';conf.write_text(f'pid {t}/nginx.pid; error_log stderr; events {{}} http {{ access_log off; client_body_temp_path {t}/body; proxy_temp_path {t}/proxy; fastcgi_temp_path {t}/fastcgi; uwsgi_temp_path {t}/uwsgi; scgi_temp_path {t}/scgi;\n'+rendered+'\n}')
   subprocess.run(['nginx','-t','-c',str(conf),'-p',t],check=True,capture_output=True)
   proc=subprocess.Popen(['nginx','-c',str(conf),'-p',t,'-g','daemon off;'],stderr=subprocess.PIPE)
   def req(path,headers={},method='GET'):
    r=urllib.request.Request(f'http://127.0.0.1:{port}'+path,headers=headers,method=method,data=b'{}' if method=='POST' else None)
    try:
     with urllib.request.urlopen(r,timeout=3) as res: return res.status,res.read()
    except urllib.error.HTTPError as e:return e.code,e.read()
   try:
    for _ in range(50):
     try: req('/');break
     except urllib.error.URLError: time.sleep(.05)
    else: raise RuntimeError('Nginx failed to start')
    assert req('/api/snapshot')[0]==401
    assert req('/api/snapshot',{'X-Climate-Hub':'web'})[0]==(200 if mode=='true' else 401)
    assert req('/api/snapshot',{'X-API-Key':secret})[0]==200
    assert req('/api/snapshot',{'X-API-Key':'incorrect','X-Climate-Hub':'web'})[0]==401
    assert req('/api/reset',{'X-Climate-Hub':'web'},'POST')[0]==(200 if mode=='true' else 401)
    assert req('/api/reset',{},'POST')[0]==401
    assert req('/api/not-allowed',{'X-Climate-Hub':'web'})[0]==404
    for path in ('/','/app.js','/style.css','/.env','/default.conf','/api/snapshot'):
     assert secret.encode() not in req(path,{'X-Climate-Hub':'web'})[1]
   finally: proc.terminate();proc.communicate(timeout=5)
finally:srv.shutdown()
print('PASS: Nginx template, automatic auth enabled/disabled, manual key precedence, unauthenticated rejection, reset routing, route allowlist and no key in served content.')
