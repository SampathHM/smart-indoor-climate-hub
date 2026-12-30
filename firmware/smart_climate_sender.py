from machine import Pin, SoftI2C
import time
led = Pin('LED', Pin.OUT)
for i in range(3):
    led.on(); time.sleep_ms(300); led.off(); time.sleep_ms(300)
print('[OK] sender startup')
# ---------- EDIT THESE SETTINGS ON EACH PICO ----------
# Use a private 2.4 GHz Wi-Fi network shared with the Docker PC.
# Keep your actual Wi-Fi password out of public repositories.
WIFI_SSID = 'YOUR_2_4_GHZ_WIFI_SSID'
WIFI_PASSWORD = 'YOUR_WIFI_PASSWORD'
MQTT_BROKER = '192.168.1.100'  # Replace with the Windows PC LAN IPv4
MQTT_PORT = 1883


import dht, ujson, machine, ubinascii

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


TELEMETRY = b'climate_system1122'
CONFIG = b'climate/sender/config'
STATE = b'climate/sender/state'
cfg = dict(version=0,temp_min=20.0,temp_max=25.0,hum_min=30.0,hum_max=60.0,mode='REAL',sim_temp=21.5,sim_hum=45.0,sample_ms=2500,publish_ms=5000,display_ms=1000,oled=True,payload='extended',onboard_led=True)
sensor = dht.DHT22(Pin(16, Pin.IN, Pin.PULL_UP))
oled = None
try:
    bus = SoftI2C(sda=Pin(0), scl=Pin(1), freq=50000, timeout=100000)
    addresses = bus.scan(); print('[I2C]', addresses)
    address = 0x3c if 0x3c in addresses else 0x3d
    if address in addresses: oled = SSD1306_I2C(128,64,bus,addr=address)
except Exception as e: print('[OLED]',e)

def encode(x): return ujson.dumps(x).encode()
def valid(c):
    try:
        return (type(c['version']) is int and c['version'] >= 0 and
          -40 <= c['temp_min'] < c['temp_max'] <= 80 and 0 <= c['hum_min'] < c['hum_max'] <= 100 and
          -40 <= c['sim_temp'] <= 80 and 0 <= c['sim_hum'] <= 100 and
          c['mode'] in ('REAL','SIM_MANUAL','SIM_AUTO','SIM_ERROR') and
          type(c['sample_ms']) is int and 2500 <= c['sample_ms'] <= 60000 and
          type(c['publish_ms']) is int and 500 <= c['publish_ms'] <= 60000 and
          type(c['display_ms']) is int and 500 <= c['display_ms'] <= 60000 and
          type(c['oled']) is bool and type(c['onboard_led']) is bool and c['payload'] in ('compact','extended'))
    except Exception: return False

def load_config():
    try:
        with open('sender_config.json') as f: saved=ujson.load(f)
        if isinstance(saved,dict):
            saved.setdefault('onboard_led',True)
            saved.setdefault('display_ms',1000)
            if valid(saved): cfg.update(saved)
    except Exception: pass
load_config()
led.value(int(cfg['onboard_led']))
th=[]; hh=[]; latest=None; sample_id=0; seq=0; errors=0; successes=0; sent=0; failed=0
sim=[(21.5,45),(28,45),(16,45),(21,80),(21,15),(28,80)]
boot=ubinascii.hexlify(machine.unique_id()).decode()+'-'+str(time.ticks_ms())+'-'+str(__import__('random').getrandbits(30))
ack_pending=True

def on_message(topic, payload):
    global ack_pending, latest
    try:
        if topic != CONFIG: return
        new=ujson.loads(payload)
        if isinstance(new,dict):
            new.setdefault('onboard_led',True)
            new.setdefault('display_ms',1000)
        if not valid(new): raise ValueError('invalid configuration')
        changed=new != cfg
        if changed:
            cfg.update(new); th.clear(); hh.clear(); latest=None
            try:
                with open('sender_config.json','w') as f: ujson.dump(cfg,f)
            except Exception as e: print('[CONFIG persistence]',e)
        led.value(int(cfg['onboard_led']))
        ack_pending=True
        print('[CONFIG applied]',cfg['version'])
    except Exception as e: print('[CONFIG rejected]',e)

link=Link('sender',[CONFIG],on_message)

def read_sample():
    global sample_id, errors, successes
    sample_id+=1
    mode=cfg['mode']; t=h=ta=ha=score=None; status='SENSOR ERROR'; ok=False
    try:
        if mode=='SIM_ERROR': raise OSError('simulated failure')
        if mode=='SIM_MANUAL': t,h=cfg['sim_temp'],cfg['sim_hum']
        elif mode=='SIM_AUTO': t,h=sim[((sample_id-1)//4)%len(sim)]
        else:
            sensor.measure(); t,h=sensor.temperature(),sensor.humidity()
        if not (-40<=t<=80 and 0<=h<=100): raise ValueError('invalid reading')
        th.append(t); hh.append(h)
        if len(th)>3: th.pop(0); hh.pop(0)
        ta=round(sum(th)/len(th),2); ha=round(sum(hh)/len(hh),2)
        flags=[]
        if ta>cfg['temp_max']: flags.append('HOT')
        elif ta<cfg['temp_min']: flags.append('COLD')
        if ha>cfg['hum_max']: flags.append('HUMID')
        elif ha<cfg['hum_min']: flags.append('DRY')
        status='+'.join(flags) or 'NORMAL'
        score=int(max(0,100-10*max(0,cfg['temp_min']-ta,ta-cfg['temp_max'])-2*max(0,cfg['hum_min']-ha,ha-cfg['hum_max'])))
        successes+=1; ok=True
    except Exception as e:
        errors+=1; th.clear(); hh.clear(); t=h=ta=ha=score=None; status='SENSOR ERROR'; print('[SENSOR ERROR]',e)
    return dict(device='pico01',boot=boot,sample=sample_id,mode=mode,temperature=t,humidity=h,avg_temperature=ta,avg_humidity=ha,comfort=score,status=status,alert=status!='NORMAL',reading_ok=ok,sensor_ok=ok if mode=='REAL' else None,config_version=cfg['version'],temp_min=cfg['temp_min'],temp_max=cfg['temp_max'],hum_min=cfg['hum_min'],hum_max=cfg['hum_max'],successful_readings=successes,failed_readings=errors)

def sensor_health(d, mode, age, limit):
    if d is None or d.get('mode') != mode:
        return 'WAIT'
    if age is None or age > limit:
        return 'STALE'
    if mode == 'SIM_ERROR':
        return 'SIM ERR'
    if mode != 'REAL':
        return 'SIM' if d.get('reading_ok') is True else 'SIM ERR'
    return 'OK' if d.get('reading_ok') is True and d.get('sensor_ok') is True else 'FAIL'

def draw(d, now):
    if oled is None: return
    try:
        oled.fill(0)
        if cfg['oled']:
            wifi,mqtt=network_status(link)
            age=time.ticks_diff(now,last_sample) if d is not None else None
            health=sensor_health(d,cfg['mode'],age,cfg['sample_ms']+5000)
            draw_header(oled,'CLIMATE '+('LIVE' if cfg['mode']=='REAL' else 'SIM'),wifi)
            if d and d['reading_ok'] and health not in ('STALE','WAIT'):
                oled.text('T: %.1f C'%d['avg_temperature'],0,13)
                oled.text('H: %.1f %%'%d['avg_humidity'],0,23)
                oled.text(('C:%d '%d['comfort']+d['status'])[:16],0,33)
            else:
                oled.text('T: -- C',0,13)
                oled.text('H: -- %',0,23)
                oled.text('Waiting...' if health=='WAIT' else 'No valid reading',0,33)
            oled.hline(0,42,128,1)
            oled.text('MQTT:OK' if mqtt else 'MQTT:NO',0,45)
            oled.text('DHT22:'+health,0,55)
        oled.show()
    except Exception as e: print('[OLED]',e)

last_sample=time.ticks_ms(); last_pub=time.ticks_ms(); last_state=time.ticks_ms(); was_online=False
last_visual=None
last_draw=last_sample; drawn_sample=-1
last_health=None
draw(latest,time.ticks_ms())
while True:
    online=link.poll(); now=time.ticks_ms()
    if online and (ack_pending or not was_online or time.ticks_diff(now,last_state)>=15000):
        if link.send(STATE,encode(dict(config=cfg,device='pico01',onboard_led=bool(led.value()))),True,1): ack_pending=False; last_state=now
    was_online=online
    now=time.ticks_ms()
    if time.ticks_diff(now,last_sample)>=cfg['sample_ms']:
        last_sample=now; latest=read_sample()
        print('[SAMPLE]',latest)
    now=time.ticks_ms()
    if latest and time.ticks_diff(now,last_pub)>=cfg['publish_ms']:
        last_pub=now; seq+=1; data=latest.copy(); data['sequence']=seq; data['age_ms']=time.ticks_diff(now,last_sample)
        if cfg['payload']=='compact':
            data={k:data[k] for k in ('device','boot','sample','sequence','mode','temperature','humidity','avg_temperature','avg_humidity','comfort','status','alert','reading_ok','config_version','age_ms')}
        payload=encode(data)
        if link.send(TELEMETRY,payload): sent+=1
        else: failed+=1
        print('[TX]',seq,len(payload),'bytes; sent',sent,'failed',failed)
    now=time.ticks_ms(); wifi,mqtt=network_status(link)
    age=time.ticks_diff(now,last_sample) if latest is not None else None
    health=sensor_health(latest,cfg['mode'],age,cfg['sample_ms']+5000)
    health_key=(wifi,mqtt,health)
    if health_key!=last_health:
        print('[HEALTH] WiFi:',wifi,'MQTT:',mqtt,'DHT22:',health); last_health=health_key
    visual=(health_key,cfg['oled'],cfg['mode'],cfg['version'])
    if visual!=last_visual or (cfg['oled'] and sample_id!=drawn_sample and time.ticks_diff(now,last_draw)>=cfg['display_ms']):
        draw(latest,now); last_visual=visual; last_draw=now; drawn_sample=sample_id
    time.sleep_ms(30)
