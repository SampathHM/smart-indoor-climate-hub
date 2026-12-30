"""Mock GPIO and persistence tests, no physical Pico required."""
import ast, json, io
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'firmware/smart_climate_sender.py'
tree=ast.parse(p.read_text()); funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('valid','load_config','on_message')]
class LED:
 def __init__(self): self.state=0
 def value(self,v=None):
  if v is not None:self.state=v
  return self.state
cfg=dict(version=3,temp_min=20,temp_max=23,hum_min=30,hum_max=45,mode='REAL',sim_temp=21.5,sim_hum=45,sample_ms=2500,publish_ms=5000,oled=True,payload='extended',onboard_led=False)
legacy={k:v for k,v in cfg.items() if k!='onboard_led'}
files={'sender_config.json':json.dumps(legacy)}
class FakeFile(io.StringIO):
 def __exit__(self,*args):
  if self.writable_flag:files[self.filename]=self.getvalue()
  self.close()
def open_fake(name,mode='r'):
 f=FakeFile(files[name] if mode=='r' else '');f.filename=name;f.writable_flag=mode=='w';return f
led=LED(); scope=dict(cfg=cfg,led=led,ujson=json,open=open_fake,CONFIG=b'config',th=[],hh=[],latest=None,ack_pending=False)
exec(compile(ast.Module(body=funcs,type_ignores=[]),str(p),'exec'),scope)
scope['load_config']();assert cfg['onboard_led'] is True and cfg['temp_max']==23
for v in [True,False]:
 new={**cfg,'version':cfg['version']+1,'onboard_led':v};scope['on_message'](b'config',json.dumps(new));assert led.state==int(v) and cfg['onboard_led']==v and json.loads(files['sender_config.json'])['onboard_led']==v and scope['ack_pending']
old=cfg.copy();scope['on_message'](b'config',json.dumps({**cfg,'onboard_led':'true'}));assert cfg==old and led.state==0
scope['on_message'](b'config',json.dumps({**legacy,'version':9}));assert cfg['version']==9 and led.state==1
assert "payload='extended',onboard_led=True" in p.read_text()
assert "led.value(1 if latest['alert'] else 0)" not in p.read_text()
assert 'onboard_led=bool(led.value())' in p.read_text()
print('PASS: legacy saved config migration, immediate ON/OFF, persistence, invalid values, legacy MQTT config, no alert overwrite, reported GPIO.')
assert cfg['display_ms']==1000
new={**cfg,'version':10,'display_ms':7500};scope['on_message'](b'config',json.dumps(new));assert cfg['display_ms']==7500 and json.loads(files['sender_config.json'])['display_ms']==7500
for v in [499,60001,False,'1000',500.5]:
 scope['on_message'](b'config',json.dumps({**cfg,'display_ms':v}));assert cfg['display_ms']==7500
print('PASS: V10 sender display interval validation and persistence.')
