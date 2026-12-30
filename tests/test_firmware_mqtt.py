"""Desktop loopback protocol smoke test; no MicroPython/hardware required."""
import ast
import socket
import struct
import select
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def get_client(role):
    p = ROOT / 'firmware' / ('smart_climate_' + role + '.py')
    tree = ast.parse(p.read_text(), filename=str(p))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MQTTClient')
    scope = dict(socket=socket, struct=struct, select=select)
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(p), 'exec'), scope)
    return scope['MQTTClient']

def readn(s, n):
    b = b''
    while len(b) < n:
        part = s.recv(n-len(b))
        if not part:
            raise EOFError()
        b += part
    return b

def packet(s):
    head = readn(s, 1)[0]
    n, m = 0, 1
    while True:
        c = readn(s, 1)[0]
        n += (c & 127)*m
        if c < 128:
            return head, readn(s, n)
        m *= 128

def send(s, head, body=b''):
    assert len(body) < 128
    s.sendall(bytes((head, len(body))))
    if body:
        s.sendall(body)

def field(s):
    return struct.pack('!H', len(s)) + s

def test(role):
    Client = get_client(role)
    listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(1)
    listener.settimeout(4)
    errors = []
    def broker():
        try:
            conn, _ = listener.accept()
            with conn:
                conn.settimeout(4)
                op, b = packet(conn)
                assert op == 0x10 and b[:7] == b'\x00\x04MQTT\x04' and b[7] == 46
                assert b[10:] == field(b'test') + field(b'avail') + field(b'offline')
                send(conn, 0x20, b'\x00\x00')
                op, b = packet(conn); assert op == 0x82 and b[2:] == field(b'config') + b'\x01'
                send(conn, 0x33, field(b'config') + b'\x00\x10' + b'{}')
                assert packet(conn) == (0x40, b'\x00\x10')
                send(conn, 0x90, b[:2] + b'\x01')
                op, b = packet(conn); assert op == 0x33 and b[:7] == field(b'avail') and b[9:] == b'online'
                send(conn, 0x40, b[7:9])
                op, b = packet(conn); assert op == 0x30 and b == field(b'telemetry') + b'x'*300
                assert packet(conn) == (0xc0, b'')
                send(conn, 0xd0)
        except BaseException as e:
            errors.append(e)
    thread = threading.Thread(target=broker); thread.start()
    c = Client(b'test','127.0.0.1',listener.getsockname()[1]); received = []
    try:
        c.set_callback(lambda topic,payload: received.append((topic,payload)))
        c.set_last_will(b'avail',b'offline',True,1)
        c.connect(timeout=3)
        c.subscribe(b'config',1)
        assert received == [(b'config',b'{}')]
        c.publish(b'avail',b'online',True,1)
        c.publish(b'telemetry',b'x'*300)
        c.ping()
        assert c.poller.poll(3000)
        c.check_msg(); assert not c.ping_pending
    finally:
        if c.sock: c.sock.close()
        thread.join(5); listener.close()
    if errors: raise errors[0]
    assert not thread.is_alive()
    print(role + ': PASS connect, will, retained QoS1 callback, SUBACK, QoS1 publish/PUBACK, multi-byte length, ping')

if __name__ == '__main__':
    for role in ('sender','receiver'): test(role)
