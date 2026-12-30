"""Optional desktop browser integration test (requires playwright and Chromium). Mock API, not Docker."""
import json, threading, time, pathlib
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).resolve().parents[1]/'web_app'
cfg=dict(version=1,temp_min=20,temp_max=25,hum_min=30,hum_max=60,mode='REAL',sim_temp=21.5,sim_hum=45,sample_ms=2500,publish_ms=5000,display_ms=1000,oled=True,payload='extended',onboard_led=False)
ctl=dict(version=1,mode='AUTO',fan=False,alert_led=False,onboard_led=False,oled=True,buzzer_enabled=True,display_ms=1000,state_ms=15000)
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(root),**kw)
 def log_message(self,*a):pass
 def response(self,obj,code=200):
  b=json.dumps(obj).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if not self.path.startswith('/api/'):return super().do_GET()
  if self.headers.get('x-api-key')!='test':return self.response({'error':'Invalid API key'},401)
  if self.path=='/api/snapshot':return self.response(dict(config=cfg,controls=ctl,sender={'config':cfg,'onboard_led':cfg['onboard_led']},receiver=ctl,senderAvailability='online',receiverAvailability='online',latest=dict(received_at=int(time.time()*1000),reading_ok=True,avg_temperature=22.2,avg_humidity=45,temperature=22.1,humidity=45,comfort=100,status='NORMAL',mode='REAL',sequence=2)))
  if self.path.startswith('/api/history'):return self.response([dict(time='2026-12-12T12:00:00Z',temperature=22,humidity=45,comfort=100),dict(time='2026-12-12T12:00:30Z',temperature=23,humidity=46,comfort=100)])
  if self.path=='/api/alerts':return self.response([])
  return self.response({},404)
 def do_POST(self):
  if self.headers.get('x-api-key')!='test':return self.response({'error':'Invalid API key'},401)
  body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  if self.path=='/api/config':cfg.update(body);cfg['version']+=1;return self.response({'desired':cfg},202)
  if self.path=='/api/control':ctl.update(body);ctl['version']+=1;return self.response({'desired':ctl},202)
  if self.path=='/api/beep':return self.response({'delivery':'queued'},202)
  return self.response({},404)
s=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=s.serve_forever,daemon=True).start()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=('/usr/bin/chromium' if pathlib.Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=b.new_page(viewport={'width':1280,'height':800});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(f'http://127.0.0.1:{s.server_port}')
 page.wait_for_function("document.querySelector('#notice').textContent.includes('Automatic access unavailable')")
 page.fill('#key','bad');page.click('#login button');page.wait_for_function("document.querySelector('#notice').textContent.includes('Invalid API key')")
 page.fill('#key','test');page.click('#login button');page.wait_for_function("document.querySelector('#temp').textContent==='22.2°C'")
 page.click('[data-tab=controls]');page.wait_for_function("!document.querySelector('#senderForm fieldset').disabled");page.fill('[name=temp_max]','28');page.click('#senderForm button');page.wait_for_function("document.querySelector('#configMsg').textContent.includes('v2')");assert cfg['temp_max']==28
 page.select_option('#receiverForm [name=mode]','MANUAL');page.check('#receiverForm [name=fan]');page.click('#receiverForm button');page.wait_for_function("document.querySelector('#controlMsg').textContent.includes('v2')");assert ctl['fan']
 page.locator('#senderForm [name=display_ms]').fill('7500');page.click('#senderForm button');page.wait_for_function("document.querySelector('#configMsg').textContent.includes('v3')");assert cfg['display_ms']==7500
 page.locator('#receiverForm [name=display_ms]').fill('8000');page.locator('#receiverForm [name=state_ms]').fill('3000');page.click('#receiverForm button');page.wait_for_function("document.querySelector('#controlMsg').textContent.includes('v3')");assert ctl['display_ms']==8000 and ctl['state_ms']==3000
 page.click('[data-tab=settings]');page.locator('#webRateForm [name=web_ms]').fill('500');page.click('#webRateForm button');assert page.evaluate('webMs')==500;assert page.evaluate("localStorage.getItem('climatehub.webRefreshMs')")=='500';page.wait_for_function("document.querySelector('#liveBadge').textContent.includes('0.5s')")
 page.reload();page.wait_for_function('webMs===500');assert page.locator('#webRateForm [name=web_ms]').input_value()=='500';page.fill('#key','test');page.click('#login button');page.wait_for_function("document.querySelector('#temp').textContent==='22.2°C'")
 page.click('[data-tab=settings]');page.locator('#webRateForm [name=web_ms]').fill('10000');page.click('#webRateForm button');assert page.evaluate('webMs')==10000;assert page.evaluate("setWebRate(100)===false && webMs===10000");page.locator('#webRateForm [name=web_ms]').fill('2000');page.click('#webRateForm button');assert page.evaluate('webMs')==2000
 page.click('[data-tab=history]');page.click('#report');page.wait_for_function("document.querySelectorAll('canvas').length===3");with_download=page.expect_download();
 with with_download as download:page.click('#csv')
 assert download.value.suggested_filename=='climate-1h-REAL.csv'
 page.click('[data-tab=overview]');page.screenshot(path='desktop-test.png');page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(300);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');page.screenshot(path='mobile-test.png');page.click('[data-tab=settings]');page.click('#logout');assert page.locator('#connection').inner_text()=='Disconnected';assert not errors,errors
 b.close()
s.shutdown();print('PASS: mock browser login, telemetry, controls, history, CSV, mobile layout, logout; no JS runtime errors')
