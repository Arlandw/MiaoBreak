"""Hatsu USB transport. Studio only receives read requests; writes use vendor HID."""
import struct
from hashlib import sha256
import time
import hid
from serial import Serial
from serial.tools.list_ports import comports

VID, PID = 0x1D50, 0x615E
MODES = {3: "Function", 4: "Wave", 10: "Ripple", 11: "Rain", 12: "Breathing", 13: "Reactive", 5: "Dark"}
SLEEP = (15, 5, 30, 60)
DEFAULT = (4 << 16, 0)
MAGIC = b"\x01HS\x01"


def validate(word, sleep):
    if (type(word) is not int or type(sleep) is not int or not 0 <= word < 1 << 26
            or not 0 <= sleep < 4 or (word >> 16 & 15) not in MODES
            or (word >> 22 & 3) == 3 or word >> 24 == 3
            or any((word >> i & 15) > 8 for i in range(0, 16, 4))):
        raise ValueError("Unsupported lighting or sleep values.")
    return word, sleep


def decode(raw):
    if len(raw) != 16 or raw[:4] != MAGIC or raw[12] > 3 or raw[14:] != b"\x01\x01":
        raise ValueError("Unrecognized companion protocol.")
    word, sleep = validate(*struct.unpack_from("<IB", raw, 4))
    return dict(profile=(word, sleep), left=raw[9], right=raw[10], unlocked=bool(raw[11] & 1),
                split=bool(raw[11] & 2), host=raw[12], layer=raw[13],
                diagnostics=bool(raw[11] & 4))


DIRECT = "Hatsu Left"
RECEIVER = "Hatsu Receiver"


def controller():
    devices = [d for d in hid.enumerate(VID, PID)
               if d["product_string"] in (DIRECT, RECEIVER) and d["interface_number"] >= 0]
    products = {d["product_string"] for d in devices}
    ids = {d["serial_number"] for d in devices if d["serial_number"]}
    if len(products) > 1 or len(ids) > 1:
        raise ValueError("Connect one Hatsu at a time.")
    ports = [p.device for p in comports() if (p.vid, p.pid) == (VID, PID) and p.serial_number in ids]
    vendor = next((d["path"] for d in devices if d["usage_page"] == 0xFF53 and d["usage"] == 1), None)
    return next(iter(products), None), ports[0] if len(ports) == 1 else None, vendor


def discover():
    """Direct only. Do not accept the receiver as proof of a Direct reconnect."""
    name, port, vendor = controller()
    return (True, port, vendor) if name == DIRECT else (False, None, None)


def exchange(path, profile=None, diagnostics=False):
    dev = hid.device()
    try:
        dev.open_path(path)
        state = decode(bytes(dev.get_feature_report(1, 16)))
        if profile is not None:
            if not state["unlocked"]:
                raise ValueError("Hold Dot and tap U to unlock, then apply again.")
            if not state["split"]:
                raise ValueError("Wake both halves before applying.")
            packet = MAGIC + struct.pack("<IB7x", *validate(*profile))
            if dev.send_feature_report(packet) != len(packet):
                raise IOError("Incomplete settings transfer.")
            state = decode(bytes(dev.get_feature_report(1, 16)))
            if state["profile"] != profile:
                raise IOError("Settings could not be confirmed.")
        if diagnostics:
            state["source"] = sha256(path).hexdigest()[:16]
            if state["diagnostics"]:
                try:
                    report = bytes(dev.get_feature_report(2,16))
                    if len(report) != 16 or report[:4] != b"\x02HB\x01":
                        raise ValueError("Invalid battery report")
                    state["samples"] = (report[4:10], report[10:])
                except (OSError, ValueError, TypeError):
                    state["report_error"] = True
        return state
    finally:
        dev.close()


# Pinned Studio schema: only varints and length-delimited fields are needed here.
def fields(buf):
    pos = 0
    def number():
        nonlocal pos
        value = 0
        for shift in range(0, 70, 7):
            if pos >= len(buf):
                break
            byte = buf[pos]
            pos += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError("Invalid Studio number.")
    while pos < len(buf):
        tag = number()
        if tag & 7 == 0:
            value = number()
        elif tag & 7 == 2:
            n = number()
            if pos + n > len(buf):
                raise ValueError("Short Studio response.")
            value = buf[pos:pos+n]
            pos += n
        else:
            raise ValueError("Unknown Studio field.")
        yield tag >> 3, value


def rpc(port, seq, subsystem, method, behavior=None):
    if (subsystem, method) not in ((3, 1), (3, 2), (5, 1), (4, 2)):
        raise ValueError("Read-only Studio connection.")
    if not 1 <= seq < 128:
        raise ValueError("Invalid sequence.")
    body = [method * 8, 1]
    if subsystem == 4:
        if not 0 < behavior < 128:
            raise ValueError("Invalid behavior ID.")
        body = [18, 2, 8, behavior]
    port.write(bytes([0xAB, 8, seq, subsystem * 8 + 2, len(body), *body, 0xAD]))
    frame, escaped = None, False
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        for c in port.read(max(1, min(4096, port.in_waiting))):
            if escaped:
                frame.append(c)
                escaped = False
            elif c == 0xAB:
                frame = bytearray()
            elif frame is None:
                continue
            elif c == 0xAC:
                escaped = True
            elif c == 0xAD:
                data = dict(fields(bytes(frame))).get(1, b"")
                frame = None
                response = dict(fields(data))
                if response.get(1) == seq:
                    if subsystem not in response:
                        raise ValueError("Studio refused the read. Unlock with Dot + U.")
                    return dict(fields(response[subsystem]))[method]
            else:
                frame.append(c)
            if frame is not None and len(frame) > 65536:
                raise ValueError("Oversized Studio response.")
    raise TimeoutError("Select USB with Dot + Z, close the Studio tab and retry.")


def studio(port_name, expected=DIRECT):
    with Serial(port_name, 115200, timeout=0.1, write_timeout=1) as port:
        time.sleep(0.15)
        name = dict(fields(rpc(port, 1, 3, 1)))[1].decode()
        if name != expected or name not in (DIRECT, RECEIVER):
            raise ValueError("Unexpected Studio device.")
        if not rpc(port, 2, 3, 2):
            return None
        layers = []
        for tag, layer in fields(rpc(port, 3, 5, 1)):
            if tag != 1:
                continue
            attrs = dict(fields(layer))
            keys = []
            for field, binding in fields(layer):
                if field == 3:
                    b = dict(fields(binding))
                    n = b.get(1, 0)
                    keys.append([(n >> 1) ^ -(n & 1), b.get(2, 0), b.get(3, 0)])
            if len(keys) != 52:
                raise ValueError("Unexpected key count.")
            layers.append(dict(name=attrs.get(2, b"").decode(), bindings=keys))
        if not layers:
            raise ValueError("Empty layout.")
        ids = sorted({key[0] for layer in layers for key in layer["bindings"]})
        names = {}
        for seq, key in enumerate(ids, 4):
            if 0 < key < 128 and seq < 128:
                info = dict(fields(rpc(port, seq, 4, 2, key)))
                names[key] = info.get(2, b"").decode()
        return dict(layers=layers, behaviors=names)
