from machine import Pin, I2C, SoftI2C
import time as utime
led_pin=Pin('LED',Pin.OUT)
for i in range(3):
    led_pin.on(); utime.sleep_ms(300); led_pin.off(); utime.sleep_ms(300)
    led_pin.on()
print('[OK] receiver startup')
# ---------- EDIT THESE SETTINGS ON EACH PICO ----------
# Use a private 2.4 GHz Wi-Fi network shared with the Docker PC.
# Keep your actual Wi-Fi password out of public repositories.
WIFI_SSID = 'YOUR_2_4_GHZ_WIFI_SSID'
WIFI_PASSWORD = 'YOUR_WIFI_PASSWORD'
MQTT_BROKER = '192.168.1.100'  # Replace with the Windows PC LAN IPv4
MQTT_PORT = 1883

OLED_STATUS_REFRESH_MS = 1000
STATE_REPORT_MS = 15000

import math, ujson

import framebuf
class SSD1306_I2C(framebuf.FrameBuffer):
    def __init__(self,width,height,i2c,addr=0x3c):
        self.width,self.height,self.i2c,self.addr=width,height,i2c,addr
        self.buffer=bytearray(width*height//8)
        super().__init__(self.buffer,width,height,framebuf.MONO_VLSB)
        for cmd in (0xAE,0x20,0x00,0x40,0xA1,0xC8,0xA8,height-1,0xD3,0,0xDA,0x12,0xD5,0x80,0xD9,0xF1,0xDB,0x30,0x81,0x7F,0xA4,0xA6,0x8D,0x14,0xAF): self.cmd(cmd)
        self.fill(0); self.show()
    def cmd(self,value): self.i2c.writeto(self.addr,bytes((0x80,value)))
    def show(self):
        for cmd in (0x21,0,self.width-1,0x22,0,self.height//8-1): self.cmd(cmd)
        for i in range(0,len(self.buffer),32):
            self.i2c.writeto(self.addr,b'\x40'+self.buffer[i:i+32])


import socket, select, struct

class MQTTClient:
    def __init__(self, client_id, server, port=1883, keepalive=30):
        self.client_id, self.server, self.port = client_id, server, port
        self.keepalive = keepalive
        self.sock = None
        self.callback = None
        self.will = None
        self.packet_id = 0
        self.ping_pending = False

    @staticmethod
    def _field(value):
        return struct.pack('!H', len(value)) + value

    @staticmethod
    def _length(n):
        out = bytearray()
        while True:
            digit = n % 128
            n //= 128
            out.append(digit | (128 if n else 0))
            if not n:
                return bytes(out)

    def _next_id(self):
        self.packet_id = self.packet_id % 65535 + 1
        return struct.pack('!H', self.packet_id)

    def _write(self, header, body=b''):
        data = bytes((header,)) + self._length(len(body)) + body
        view = memoryview(data)
        while len(view):
            count = self.sock.send(view)
            if not count:
                raise OSError('MQTT socket write failed')
            view = view[count:]

    def _read_exact(self, n):
        data = bytearray()
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise OSError('MQTT socket closed')
            data.extend(chunk)
        return bytes(data)

    def _packet(self):
        header = self._read_exact(1)[0]
        length, multiplier = 0, 1
        for _ in range(4):
            digit = self._read_exact(1)[0]
            length += (digit & 127) * multiplier
            if not digit & 128:
                if length > 8192:
                    raise ValueError('MQTT packet exceeds local 8192-byte limit')
                return header, self._read_exact(length)
            multiplier *= 128
        raise ValueError('Invalid MQTT packet length')

    def set_callback(self, callback):
        self.callback = callback

    def set_last_will(self, topic, message, retain=False, qos=0):
        if qos not in (0, 1):
            raise ValueError('Unsupported QoS')
        self.will = (topic, message, retain, qos)

    def connect(self, timeout=5):
        addr = socket.getaddrinfo(self.server, self.port, 0, socket.SOCK_STREAM)[0]
        self.sock = socket.socket(addr[0], addr[1], addr[2])
        self.sock.settimeout(timeout)
        self.sock.connect(addr[-1])
        flags = 2
        payload = self._field(self.client_id)
        if self.will:
            topic, message, retain, qos = self.will
            flags |= 4 | (qos << 3) | (32 if retain else 0)
            payload += self._field(topic) + self._field(message)
        header = self._field(b'MQTT') + bytes((4, flags)) + struct.pack('!H', self.keepalive)
        self._write(0x10, header + payload)
        kind, body = self._packet()
        if kind != 0x20 or len(body) != 2 or body[1] != 0:
            raise OSError('MQTT connection rejected: ' + str(body))
        self.ping_pending = False
        self.poller = select.poll()
        self.poller.register(self.sock, select.POLLIN)

    def _handle(self, header, body):
        kind = header & 0xF0
        if kind == 0xD0:
            self.ping_pending = False
        elif kind == 0x30:
            if len(body) < 2:
                raise ValueError('Invalid MQTT publish')
            size = struct.unpack('!H', body[:2])[0]
            pos = 2 + size
            qos = (header >> 1) & 3
            if not size or pos > len(body) or qos not in (0, 1):
                raise ValueError('Invalid MQTT topic or QoS')
            topic = body[2:pos]
            packet_id = b''
            if qos == 1:
                packet_id = body[pos:pos+2]
                if len(packet_id) != 2:
                    raise ValueError('Missing MQTT packet ID')
                pos += 2
            if self.callback:
                self.callback(topic, body[pos:])
            if qos == 1:
                self._write(0x40, packet_id)
        elif kind == 0xE0:
            raise OSError('MQTT broker disconnected')

    def _await_ack(self, kind, packet_id):
        for _ in range(64):
            header, body = self._packet()
            if header == kind and body[:2] == packet_id:
                return body
            self._handle(header, body)
        raise OSError('MQTT acknowledgement not received')

    def subscribe(self, topic, qos=0):
        if qos not in (0, 1):
            raise ValueError('Unsupported QoS')
        packet_id = self._next_id()
        self._write(0x82, packet_id + self._field(topic) + bytes((qos,)))
        ack = self._await_ack(0x90, packet_id)
        if len(ack) != 3 or ack[2] not in (0, 1):
            raise OSError('MQTT subscription rejected')

    def publish(self, topic, message, retain=False, qos=0):
        if qos not in (0, 1):
            raise ValueError('Unsupported QoS')
        packet_id = self._next_id() if qos else b''
        self._write(0x30 | (qos << 1) | int(retain), self._field(topic) + packet_id + message)
        if qos:
            self._await_ack(0x40, packet_id)

    def check_msg(self):
        events = self.poller.poll(0)
        if events:
            if not events[0][1] & select.POLLIN:
                raise OSError('MQTT socket unavailable')
            self._handle(*self._packet())

    def ping(self):
        if self.ping_pending:
            raise OSError('MQTT ping response missing')
        self._write(0xC0)
        self.ping_pending = True


import network, time, machine, ubinascii

class Link:
    def __init__(self, role, topics, callback):
        self.role, self.topics, self.callback = role, topics, callback
        self.client = None
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.next_retry = time.ticks_ms()
        self.last_ping = time.ticks_ms()
        self.avail = ('climate/'+role+'/availability').encode()
    def close(self):
        if self.client:
            try: self.client.sock.close()
            except Exception: pass
        self.client = None
        self.next_retry = time.ticks_add(time.ticks_ms(), 5000)
    def send(self, topic, payload, retain=False, qos=0):
        if not self.client: return False
        try:
            self.client.sock.settimeout(3)
            self.client.publish(topic, payload, retain=retain, qos=qos)
            return True
        except Exception as e:
            print('[MQTT send]', e); self.close(); return False
    def poll(self):
        now = time.ticks_ms()
        if not self.wlan.isconnected():
            if self.client: self.close()
            if time.ticks_diff(now, self.next_retry) >= 0:
                try:
                    print('[WIFI] connecting to', WIFI_SSID); self.wlan.connect(WIFI_SSID, WIFI_PASSWORD)
                except Exception as e: print('[WIFI]', e)
                self.next_retry = time.ticks_add(now, 15000)
            return False
        if not self.client:
            if time.ticks_diff(now, self.next_retry) < 0: return False
            try:
                c = MQTTClient(self.role.encode()+b'-'+ubinascii.hexlify(machine.unique_id()), MQTT_BROKER, port=MQTT_PORT, keepalive=30)
                self.client = c
                c.set_callback(self.callback)
                c.set_last_will(self.avail, b'offline', retain=True, qos=1)
                c.connect(timeout=5)
                c.sock.settimeout(3)
                for topic in self.topics:
                    c.sock.settimeout(3)
                    c.subscribe(topic, qos=1)
                self.last_ping = now
                self.send(self.avail, b'online', True, 1)
                print('[MQTT] connected', self.role, self.wlan.ifconfig()[0])
                return self.client is not None
            except Exception as e:
                print('[MQTT connect]', e); self.close(); return False
        try:
            self.client.check_msg()
            if self.client and time.ticks_diff(now, self.last_ping) >= 10000:
                self.client.ping(); self.last_ping = now
        except Exception as e:
            print('[MQTT poll]', e); self.close()
        return self.client is not None

def network_status(link):
    wifi = link.wlan.isconnected()
    return wifi, wifi and link.client is not None

def draw_wifi_icon(oled, connected, x=114, y=0):
    for x1,y1,x2,y2 in ((0,3,3,1),(3,1,6,0),(6,0,9,1),(9,1,12,3),
                         (2,5,4,3),(4,3,8,3),(8,3,10,5),
                         (4,7,6,5),(6,5,8,7)):
        oled.line(x+x1,y+y1,x+x2,y+y2,1)
    oled.pixel(x+6,y+8,1)
    if not connected:
        oled.line(x,y+1,x+10,y+8,0)
        oled.line(x+2,y,x+12,y+7,0)
        oled.line(x+1,y,x+11,y+8,1)

def draw_header(oled, title, wifi):
    oled.text(title[:14],0,0)
    draw_wifi_icon(oled,wifi)
    oled.hline(0,10,128,1)

MQTT_CONTROL=b'picow/control'
MQTT_TOPIC_OLED=b'sujeewa/pico/oled'
MQTT_TOPIC_ALERT=b'sujeewa/pico/alert'
CONTROL=b'climate/receiver/control'
STATE=b'climate/receiver/state'
TELEMETRY=b'climate_system1122'
SENDER_STATE=b'climate/sender/state'
SENDER_AVAIL=b'climate/sender/availability'
alert_led=Pin(15,Pin.OUT); alert_led.off()
buzzer=Pin(18,Pin.OUT); buzzer.off()
i2c_oled=SoftI2C(sda=Pin(2),scl=Pin(3),freq=50000,timeout=100000)
oled=None
try:
    addresses=i2c_oled.scan(); print('[I2C]',addresses)
    if 0x3c in addresses or 0x3d in addresses:
        oled=SSD1306_I2C(128,64,i2c_oled,addr=0x3c if 0x3c in addresses else 0x3d)
except Exception as e: print('[OLED]',e)
oled_line1 = "Indoor Climate"
oled_line2 = "T:--.-C"
oled_line3 = "H:--.-%"

fan_spinning = False
fan_angle = 0.0
FAN_CX = 94
FAN_CY = 23
FAN_RADIUS = 9

def draw_circle_outline(cx, cy, r, col=1):
    steps = 24
    for i in range(steps):
        a1 = (2 * math.pi * i) / steps
        a2 = (2 * math.pi * (i + 1)) / steps
        x1 = int(cx + r * math.cos(a1))
        y1 = int(cy + r * math.sin(a1))
        x2 = int(cx + r * math.cos(a2))
        y2 = int(cy + r * math.sin(a2))
        oled.line(x1, y1, x2, y2, col)

def draw_fan(cx, cy, r, angle_rad, spinning=True):
    oled.fill_rect(66, 12, 62, 28, 0)

    draw_circle_outline(cx, cy, r, 1)

    blade_len = r - 3
    for b in range(3):
        theta = angle_rad + b * (2 * math.pi / 3)
        tip_x = int(cx + blade_len * math.cos(theta))
        tip_y = int(cy + blade_len * math.sin(theta))

        perp = theta + (math.pi / 2)
        w = 2
        left_x = int(cx + (blade_len * 0.65) * math.cos(theta) + w * math.cos(perp))
        left_y = int(cy + (blade_len * 0.65) * math.sin(theta) + w * math.sin(perp))
        right_x = int(cx + (blade_len * 0.65) * math.cos(theta) - w * math.cos(perp))
        right_y = int(cy + (blade_len * 0.65) * math.sin(theta) - w * math.sin(perp))

        oled.line(cx, cy, tip_x, tip_y, 1)
        oled.line(cx, cy, left_x, left_y, 1)
        oled.line(cx, cy, right_x, right_y, 1)

    oled.fill_rect(cx - 2, cy - 2, 5, 5, 1)

    oled.text("FAN ON" if spinning else "FAN OFF", 68, 33)

class RemoteSensorHealth:
    def __init__(self):
        self.sample_ms=2500; self.publish_ms=5000
        self.reset()
    def reset(self):
        self.data=None; self.received=None
        self.sample_key=None; self.reported_age=0; self.sender_offline=False
    def config(self,d):
        c=d.get('config',{})
        for k,lo in (('sample_ms',2500),('publish_ms',500)):
            n=c.get(k)
            if type(n) is int and lo<=n<=60000: setattr(self,k,n)
    def availability(self,msg):
        if msg==b'offline':
            self.reset(); self.sender_offline=True
        elif msg==b'online':
            self.sender_offline=False
    def ingest(self,d,now):
        if not isinstance(d,dict) or d.get('device')!='pico01': return False
        if d.get('mode') not in ('REAL','SIM_MANUAL','SIM_AUTO','SIM_ERROR'): return False
        if type(d.get('reading_ok')) is not bool: return False
        if type(d.get('sample')) is not int or not isinstance(d.get('boot'),str): return False
        if self.sender_offline: return False
        key=(d['boot'],d['sample'],d['mode'],d.get('config_version'))
        age=d.get('age_ms',0)
        if type(age) is not int or age<0: age=0
        if key!=self.sample_key:
            self.sample_key=key; self.reported_age=age
        else:
            self.reported_age=max(age,self.reported_age+max(0,time.ticks_diff(now,self.received)))
        self.data=d; self.received=now
        return True
    def health(self,now,wifi,mqtt):
        if not wifi or not mqtt: return 'NO LINK',None
        if self.sender_offline: return 'OFFLINE',None
        if self.data is None: return 'WAIT',None
        age=self.reported_age+max(0,time.ticks_diff(now,self.received))
        if time.ticks_diff(now,self.received)>max(10000,2*self.publish_ms+3000) or age>self.sample_ms+self.publish_ms+5000:
            return 'STALE',age
        d=self.data; mode=d['mode']
        if mode=='SIM_ERROR': return 'SIM ERR',age
        if mode!='REAL': return ('SIM' if d['reading_ok'] else 'SIM ERR'),age
        t=d.get('temperature'); h=d.get('humidity')
        valid=type(t) in (int,float) and type(h) in (int,float) and -40<=t<=80 and 0<=h<=100
        ok=d['reading_ok'] is True and d.get('sensor_ok',True) is True and valid
        return ('OK' if ok else 'FAIL'),age

remote=RemoteSensorHealth()

def render_screen(now, refresh_data=True):
    global shown_data
    if oled is None: return
    oled.fill(0)
    if not display_enabled:
        oled.show(); return
    wifi,mqtt=network_status(link)
    health,age=remote.health(now,wifi,mqtt)
    draw_header(oled,str(oled_line1),wifi)
    if refresh_data:
        shown_data=remote.data
    if health in ('OK','SIM') and shown_data is not None and shown_data.get('reading_ok') is True:
        d=shown_data
        t=d.get('avg_temperature'); h=d.get('avg_humidity')
        if type(t) not in (int,float) or not -40<=t<=80: t=d.get('temperature')
        if type(h) not in (int,float) or not 0<=h<=100: h=d.get('humidity')
        tline='T:%.1fC'%t if type(t) in (int,float) and -40<=t<=80 else 'T:--'
        hline='H:%.1f%%'%h if type(h) in (int,float) and 0<=h<=100 else 'H:--'
        oled.text(oled_line2 if oled_line2==tline else tline,0,15)
        oled.text(oled_line3 if oled_line3==hline else hline,0,27)
    else:
        oled.text('T:--',0,15); oled.text('H:--',0,27)
    draw_fan(FAN_CX,FAN_CY,FAN_RADIUS,fan_angle,fan_spinning)
    oled.hline(0,41,128,1)
    oled.text('MQTT:OK' if mqtt else 'MQTT:NO',0,45)
    oled.text('DATA:LIVE' if health=='OK' else 'DATA:SIM' if health=='SIM' else 'DATA:--',0,55)
    oled.show()


shown_data=None
display_enabled=True; buzzer_enabled=True; control_version=0; controlled=False
display_ms=OLED_STATUS_REFRESH_MS; state_ms=STATE_REPORT_MS
pending=True; display_dirty=True; beep_edges=0; next_beep=utime.ticks_ms(); last_event=None

def safe_render(now, refresh_data=True):
    try: render_screen(now, refresh_data)
    except Exception as e: print('[OLED]',e)

def beep(count):
    global beep_edges,next_beep
    if buzzer_enabled:
        buzzer.off(); beep_edges=count*2; next_beep=utime.ticks_ms()

def on_message(topic,msg):
    global display_ms,state_ms
    global oled_line2,oled_line3,fan_spinning,display_enabled,buzzer_enabled,control_version,controlled,pending,beep_edges,last_event,display_dirty
    try:
        if topic==TELEMETRY:
            if remote.ingest(ujson.loads(msg),utime.ticks_ms()): display_dirty=True
        elif topic==SENDER_STATE:
            remote.config(ujson.loads(msg)); display_dirty=True
        elif topic==SENDER_AVAIL:
            remote.availability(msg); display_dirty=True
        elif topic==CONTROL:
            d=ujson.loads(msg)
            for k in ('fan','alert_led','onboard_led','oled','buzzer_enabled'):
                if type(d[k]) is not bool: raise ValueError(k)
            new_display=d.get('display_ms',1000); new_state=d.get('state_ms',15000)
            if type(new_display) is not int or not 500<=new_display<=60000: raise ValueError('display_ms')
            if type(new_state) is not int or not 1000<=new_state<=60000: raise ValueError('state_ms')
            control_version=int(d['version']); controlled=True
            display_ms=new_display; state_ms=new_state
            fan_spinning=d['fan']; alert_led.value(d['alert_led']); led_pin.value(d['onboard_led']); display_enabled=d['oled']; buzzer_enabled=d['buzzer_enabled']
            if not buzzer_enabled: beep_edges=0; buzzer.off()
            pending=True; display_dirty=True
        elif topic==MQTT_CONTROL:
            if not controlled and msg in (b'ON',b'OFF'): led_pin.value(msg==b'ON'); pending=True
        elif topic==MQTT_TOPIC_OLED:
            parts=msg.decode().strip().split(' ',1); oled_line2=parts[0]; oled_line3=parts[1] if len(parts)>1 else ''; display_dirty=True
        elif topic==MQTT_TOPIC_ALERT:
            cmd=msg.decode().strip().upper()
            if cmd in ('ALERT3','HUM1','LED_OFF'):
                if not controlled:
                    fan_spinning=cmd!='LED_OFF'; alert_led.value(fan_spinning); pending=True
                if cmd!= 'LED_OFF': beep(3 if cmd=='ALERT3' else 1)
                last_event=cmd; display_dirty=True
            elif cmd=='TEST_BEEP': beep(1)
    except Exception as e: print('[COMMAND ERROR]',e)

link=Link('receiver',[CONTROL,MQTT_CONTROL,MQTT_TOPIC_OLED,MQTT_TOPIC_ALERT,SENDER_STATE,SENDER_AVAIL,TELEMETRY],on_message)
last_anim=utime.ticks_ms(); last_state=last_anim; was_online=False
last_data_draw=last_anim; last_visual=None; last_health=None
safe_render(last_anim)
while True:
    online=link.poll(); now=utime.ticks_ms()
    if not online and was_online:
        remote.reset(); display_dirty=True
    if online and (pending or not was_online or utime.ticks_diff(now,last_state)>=state_ms):
        state=dict(version=control_version,fan=fan_spinning,alert_led=bool(alert_led.value()),onboard_led=bool(led_pin.value()),oled=display_enabled,buzzer_enabled=buzzer_enabled,oled_available=oled is not None,display_ms=display_ms,state_ms=state_ms)
        if link.send(STATE,ujson.dumps(state).encode(),True,1): pending=False; last_state=now
    was_online=online
    now=utime.ticks_ms()
    if beep_edges and utime.ticks_diff(now,next_beep)>=0:
        buzzer.toggle(); beep_edges-=1; next_beep=utime.ticks_add(now,150)
        if not beep_edges: buzzer.off()
    wifi,mqtt=network_status(link); health,age=remote.health(now,wifi,mqtt)
    health_key=(wifi,mqtt,health)
    if health_key!=last_health:
        print('[HEALTH] WiFi:',wifi,'MQTT:',mqtt,'Remote DHT22:',health); last_health=health_key
    visual=(health_key,display_enabled,fan_spinning,control_version)
    animate=fan_spinning and display_enabled and utime.ticks_diff(now,last_anim)>=200
    if animate:
        last_anim=now; fan_angle=(fan_angle+0.45)%(2*math.pi)
    refresh_data=visual!=last_visual or (display_enabled and display_dirty and utime.ticks_diff(now,last_data_draw)>=display_ms)
    if refresh_data or animate:
        safe_render(now,refresh_data); last_visual=visual
        if refresh_data:
            last_data_draw=now; display_dirty=False
    utime.sleep_ms(30)
