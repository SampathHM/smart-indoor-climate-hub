"""Desktop unit tests of OLED health, freshness, and 128x64 text bounds.
Uses extracted firmware functions with fake ticks, sensors and framebuffer.
No physical Pico or running HiveMQ required.
"""
import ast, math
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
clock=SimpleNamespace(ticks_diff=lambda a,b:a-b)

def load(role, names, **scope):
    p=ROOT/'firmware'/('smart_climate_'+role+'.py')
    tree=ast.parse(p.read_text())
    chosen=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
    scope.update(time=clock)
    exec(compile(ast.Module(body=chosen,type_ignores=[]),str(p),'exec'),scope)
    return scope

common=['network_status','draw_wifi_icon','draw_header']
class OLED:
    def __init__(self): self.lines=[]; self.pixels={}
    def fill(self,n): self.lines=[]; self.pixels={}
    def text(self,t,x,y,*args):
        assert 0<=x and x+8*len(t)<=128,(t,x,y)
        assert 0<=y and y+8<=64,(t,x,y)
        self.lines.append(t)
    def hline(self,*a): pass
    def fill_rect(self,*a): pass
    def pixel(self,x,y,c):
        assert 0<=x<128 and 0<=y<64,(x,y)
        self.pixels[x,y]=c
    def line(self,x,y,x2,y2,c):
        dx=abs(x2-x); dy=-abs(y2-y); sx=1 if x<x2 else -1; sy=1 if y<y2 else -1; e=dx+dy
        while True:
            self.pixel(x,y,c)
            if x==x2 and y==y2: break
            e2=2*e
            if e2>=dy: e+=dy; x+=sx
            if e2<=dx: e+=dx; y+=sy
    def show(self): pass
class Sensor:
    def __init__(self): self.fail=False; self.calls=0
    def measure(self):
        self.calls+=1
        if self.fail: raise OSError('timeout')
    def temperature(self): return 24.5
    def humidity(self): return 48.0

screen=OLED(); sensor=Sensor(); wlan=SimpleNamespace(isconnected=lambda:True,ifconfig=lambda:('192.168.137.100',))
link=SimpleNamespace(wlan=wlan,client=object())
options=dict(oled=screen,link=link)
cfg=dict(version=1,temp_min=20,temp_max=25,hum_min=30,hum_max=60,mode='REAL',sim_temp=29,sim_hum=80,sample_ms=2500,publish_ms=5000,oled=True,payload='extended')
s=load('sender',common+['sensor_health','draw','read_sample'],**options,cfg=cfg,last_sample=0,sensor=sensor,sample_id=0,errors=0,successes=0,th=[],hh=[],sim=[(21.5,45)],boot='test')
health=s['sensor_health']; read=s['read_sample']; draw=s['draw']
assert health(None,'REAL',None,7500)=='WAIT'
d=read(); assert d['sensor_ok'] is True and health(d,'REAL',0,7500)=='OK'
assert health(d,'REAL',7501,7500)=='STALE'
draw(d,1000); assert 'DHT22:OK' in screen.lines and 'MQTT:OK' in screen.lines
initial=screen.lines[:]; icon_on=screen.pixels.copy()
s['last_sample']=8000; draw(d,8000); assert screen.lines==initial
wlan.isconnected=lambda:False; draw(d,8000)
assert 'MQTT:NO' in screen.lines and 'DHT22:OK' in screen.lines
assert screen.pixels!=icon_on
icon_off=screen.pixels.copy(); wlan.isconnected=lambda:True
link.client=None; draw(d,8000); assert screen.pixels==icon_on and 'MQTT:NO' in screen.lines
link.client=object()
s['last_sample']=0; draw(d,8000); assert 'DHT22:STALE' in screen.lines
sensor.fail=True; bad=read(); assert bad['temperature'] is None and health(bad,'REAL',0,7500)=='FAIL'
cfg['mode']='SIM_MANUAL'; dsim=read(); assert dsim['sensor_ok'] is None and health(dsim,'SIM_MANUAL',0,7500)=='SIM' and sensor.calls==2
cfg['mode']='SIM_ERROR'; derr=read(); assert health(derr,'SIM_ERROR',0,7500)=='SIM ERR' and sensor.calls==2
draw(derr,1000); assert 'DHT22:SIM ERR' in screen.lines
cfg['mode']='SIM_MANUAL'; draw(dsim,1000); assert 'DHT22:SIM' in screen.lines
cfg['mode']='REAL'; draw(bad,1000); assert 'DHT22:FAIL' in screen.lines
cfg['oled']=False; draw(d,1000); assert not screen.lines and not screen.pixels
cfg['oled']=True

r=load('receiver',common+['RemoteSensorHealth','render_screen','draw_fan','draw_circle_outline'],**options,math=math,display_enabled=True,oled_line1='Indoor Climate',oled_line2='T:99.9C',oled_line3='H:99.9%',FAN_CX=94,FAN_CY=23,FAN_RADIUS=9,fan_angle=0,fan_spinning=True)
remote=r['RemoteSensorHealth'](); r['remote']=remote
assert remote.health(0,True,True)[0]=='WAIT'
assert remote.health(0,True,False)[0]=='NO LINK'
assert not remote.ingest(dict(d,device='other'),0)
assert remote.ingest(dict(d,age_ms=1000),1000)
assert remote.health(1000,True,True)==('OK',1000)
r['render_screen'](1000); assert 'T:24.5C' in screen.lines and 'DATA:LIVE' in screen.lines and 'FAN ON' in screen.lines
assert remote.ingest(dict(d,age_ms=100),7000)
assert remote.health(7000,True,True)==('OK',7000)
assert remote.health(13000,True,True)[0]=='STALE'
r['render_screen'](13000); assert 'T:--' in screen.lines and 'DATA:--' in screen.lines
remote.ingest(bad,14000); assert remote.health(14000,True,True)[0]=='FAIL'
remote.ingest(dsim,15000); assert remote.health(15000,True,True)[0]=='SIM'
remote.ingest(derr,16000); assert remote.health(16000,True,True)[0]=='SIM ERR'
remote.availability(b'offline'); assert remote.health(17000,True,True)[0]=='OFFLINE'
assert not remote.ingest(d,17000)
remote.availability(b'online'); assert remote.health(17000,True,True)[0]=='WAIT'
compact=dict(d); compact.pop('sensor_ok'); compact['age_ms']=100
remote.ingest(compact,18000); assert remote.health(18000,True,True)[0]=='OK'
remote.config({'config':{'sample_ms':60000,'publish_ms':60000}})
assert remote.health(60000,True,True)[0]=='OK'
remote.reset(); assert remote.health(60000,True,True)[0]=='WAIT'
remote.ingest(dict(d,temperature=-40,avg_temperature=-40,humidity=100,avg_humidity=100),61000)
r['render_screen'](61000); assert 'T:-40.0C' in screen.lines and 'H:100.0%' in screen.lines
r['render_screen'](68000); assert 'Indoor Climate' in screen.lines and 'DATA:LIVE' in screen.lines
assert not any('DHT22' in x for x in screen.lines)
assert {k:v for k,v in screen.pixels.items() if k[0]>=114 and k[1]<=8}==icon_on
wlan.isconnected=lambda:False; r['render_screen'](68000)
assert 'MQTT:NO' in screen.lines and 'DATA:--' in screen.lines and 'T:--' in screen.lines
assert {k:v for k,v in screen.pixels.items() if k[0]>=114 and k[1]<=8}==icon_off
assert not any('DHT22' in x for x in screen.lines)
wlan.isconnected=lambda:True
remote.ingest(dsim,69000); r['render_screen'](69000); assert 'DATA:SIM' in screen.lines
assert not any('DHT22' in x for x in screen.lines)
r['display_enabled']=False; r['render_screen'](68000); assert not screen.lines
print('PASS: sender real/sim/error, sensor failures, receiver fresh/stale/repeated/old compact telemetry, availability, slow intervals, network states, single-page layouts, Wi-Fi icon states and text bounds.')
r['display_enabled']=True; remote.reset(); remote.ingest(dict(d,age_ms=0),70000)
r['render_screen'](70000,True); assert 'T:24.5C' in screen.lines
remote.ingest(dict(d,sample=100,temperature=27,avg_temperature=27,age_ms=0),70100)
r['render_screen'](70100,False); assert 'T:24.5C' in screen.lines and 'FAN ON' in screen.lines
r['render_screen'](71000,True); assert 'T:27.0C' in screen.lines
remote.availability(b'offline'); r['render_screen'](71100,False); assert 'T:--' in screen.lines
print('PASS: V10 independent fan redraw vs climate data refresh, immediate invalidation.')
