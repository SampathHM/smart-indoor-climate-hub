"""Exercise the actual receiver command parser with mocked GPIO and time."""
import ast, json
from pathlib import Path
from types import SimpleNamespace
p=Path(__file__).resolve().parents[1]/'firmware/smart_climate_receiver.py'
tree=ast.parse(p.read_text())
cmd=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='on_message')
class Pin:
    def __init__(self):self.state=False
    def value(self,v=None):
        if v is not None:self.state=v
        return self.state
    def off(self):self.state=False
s=dict(ujson=json,CONTROL=b'control',TELEMETRY=b'tele',SENDER_STATE=b'sender',SENDER_AVAIL=b'avail',MQTT_CONTROL=b'legacy',MQTT_TOPIC_OLED=b'oled',MQTT_TOPIC_ALERT=b'alert',display_ms=1000,state_ms=15000,control_version=0,controlled=False,fan_spinning=False,alert_led=Pin(),led_pin=Pin(),buzzer=Pin(),buzzer_enabled=True,pending=False,display_dirty=False,display_enabled=True,beep_edges=0)
exec(compile(ast.Module(body=[cmd],type_ignores=[]),str(p),'exec'),s)
base=dict(version=1,fan=True,alert_led=True,onboard_led=False,oled=True,buzzer_enabled=True)
s['on_message'](b'control',json.dumps({**base,'display_ms':6000,'state_ms':2000}));assert s['display_ms']==6000 and s['state_ms']==2000 and s['pending'] and s['fan_spinning'] and s['alert_led'].value()
for key,value in [('display_ms',499),('display_ms',60001),('state_ms',999),('state_ms',60001),('state_ms',True),('display_ms','6000')]:
    s['on_message'](b'control',json.dumps({**base,'version':2,'display_ms':6000,'state_ms':2000,key:value}));assert s['control_version']==1 and s['display_ms']==6000 and s['state_ms']==2000
s['on_message'](b'control',json.dumps({**base,'version':3}));assert s['display_ms']==1000 and s['state_ms']==15000 and s['control_version']==3
print('PASS: V10 receiver interval validation, immediate application, pending acknowledgement, old control compatibility.')
