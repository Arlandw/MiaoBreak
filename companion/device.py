"""Hatsu USB and paired Bluetooth transports for settings and Studio."""
import wireless
import struct
from hashlib import sha256
import time
import sys
if sys.platform == "linux":
    # Never detach the OS keyboard driver to access a USB feature report.
    import hidraw as hid
else:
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


class UnlockRequired(ValueError):
    """The controller rejected a preflight check before any write was attempted."""
    def __init__(self, name, port=None, path=None):
        super().__init__("Unlock Hatsu with Dot + U.")
        self.endpoint = (name, port, path)


def controller(*, usb_only=False):
    devices = [d for d in hid.enumerate(VID, PID)
               if d["product_string"] in (DIRECT, RECEIVER)
               and (d.get("interface_number", -1) >= 0 or sys.platform == "darwin")]
    products = {d["product_string"] for d in devices}
    ids = {d["serial_number"].upper() for d in devices if d["serial_number"]}
    if len(products) > 1 or len(ids) > 1:
        raise ValueError("Connect one Hatsu at a time.")
    if not products and sys.platform == "win32" and not usb_only:
        endpoint = wireless.discover()
        if endpoint:
            return DIRECT, endpoint, endpoint.encode()
    ports = [p.device for p in comports() if (p.vid, p.pid) == (VID, PID)
             and (p.serial_number or "").upper() in ids]
    if sys.platform == "darwin":
        ports = [p for p in ports if p.startswith("/dev/cu.")] or ports
    vendors = {d["path"] for d in devices if d["usage_page"] == 0xFF53 and d["usage"] == 1}
    if len(vendors) > 1:
        raise ValueError("Connect one Hatsu at a time.")
    return next(iter(products), None), ports[0] if len(ports) == 1 else None, next(iter(vendors), None)


def discover():
    """Direct only. Do not accept the receiver as proof of a Direct reconnect."""
    name, port, vendor = controller(usb_only=True)
    return (True, port, vendor) if name == DIRECT else (False, None, None)


def feature_device(path):
    return wireless.Port() if path.startswith(wireless.PREFIX.encode()) else hid.device()


def studio_port(name):
    if name.startswith(wireless.PREFIX):
        return wireless.Port(name)
    return Serial(name, 115200, timeout=0.1, write_timeout=1)


RX_MAGIC = b"\x05HX\x01"


def radio_status(raw):
    if (len(raw) != 16 or raw[:4] != RX_MAGIC or raw[4] > 2 or raw[5] > 4 or
            raw[6] > 15 or raw[7] > 3 or raw[15]):
        raise ValueError("Unexpected receiver status.")
    links = tuple(bool(raw[7] & bit) for bit in (1, 2))
    measured = [links[i] and 6 <= raw[8+i] < 255 for i in range(2)]
    return dict(mode=raw[4], active=raw[5], approved=raw[6], links=links,
                intervals=tuple(raw[8+i] * 1.25 if measured[i] else None for i in range(2)),
                latencies=tuple(raw[10+i] if measured[i] and raw[10+i] != 255 else None for i in range(2)),
                disconnects=tuple(raw[12:14]), retries=raw[14])


def set_performance(vendor, mode):
    if type(mode) is not int or mode not in range(3):
        raise ValueError("Unknown radio mode.")
    name, _, current = controller(usb_only=True)
    if name != RECEIVER or current != vendor or not vendor:
        raise ValueError("Reconnect the original receiver.")
    with_handle = feature_device(vendor)
    try:
        with_handle.open_path(vendor)
        raw = bytes(with_handle.get_feature_report(1, 16))
        state = decode(raw)
        if not raw[11] & 32 or not state["split"]:
            raise ValueError("Use updated receiver firmware, wake both halves and press Dot + U.")
        if not state["unlocked"]:
            raise UnlockRequired(RECEIVER, path=vendor)
        packet = RX_MAGIC + bytes([1, mode]) + bytes(10)
        if with_handle.send_feature_report(packet) != len(packet):
            raise IOError("Incomplete receiver command.")
    finally:
        with_handle.close()
    state = exchange(vendor)
    if state.get("radio", {}).get("mode") != mode:
        raise IOError("Receiver did not confirm the requested mode.")
    return state


def exchange(path, profile=None, diagnostics=False):
    dev = feature_device(path)
    try:
        try:
            dev.open_path(path)
        except OSError as exc:
            if sys.platform == "linux":
                raise OSError("Cannot open Hatsu HID. Install the Hatsu udev rule and reconnect USB.") from exc
            raise
        raw = bytes(dev.get_feature_report(1, 16))
        state = decode(raw)
        if profile is not None:
            if not state["unlocked"]:
                raise UnlockRequired(None, path=path)
            if not state["split"]:
                raise ValueError("Wake both halves before applying.")
            packet = MAGIC + struct.pack("<IB7x", *validate(*profile))
            if dev.send_feature_report(packet) != len(packet):
                raise IOError("Incomplete settings transfer.")
            state = decode(bytes(dev.get_feature_report(1, 16)))
            if state["profile"] != profile:
                raise IOError("Settings could not be confirmed.")
        if raw[11] & 32:
            # An older receiver or an interrupted optional read must not hide report 1.
            try:
                state["radio"] = radio_status(bytes(dev.get_feature_report(5, 16)))
            except (OSError, ValueError, TypeError):
                state["radio_error"] = True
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


def number(n):
    if type(n) is not int or not 0 <= n <= 0xffffffff:
        raise ValueError("Expected an unsigned 32-bit Studio value.")
    result = bytearray()
    while n >= 128:
        result.append(128 | (n & 127))
        n >>= 7
    return bytes(result) + bytes([n])


def field(tag, value):
    if isinstance(value, bytes):
        return number(tag * 8 + 2) + number(len(value)) + value
    return number(tag * 8) + number(value)


def rpc(port, seq, subsystem, method, behavior=None):
    if (subsystem, method) not in ((3, 1), (3, 2), (5, 1), (5, 3), (4, 1), (4, 2)):
        raise ValueError("Unsupported Studio query.")
    return _request(port, seq, subsystem, method, field(1, behavior) if subsystem == 4 and method == 2 else 1)


def _request(port, seq, subsystem, method, value):
    body = field(1, seq) + field(subsystem, field(method, value))
    packet = bytearray([0xab])
    for byte in body:
        if byte in (0xab, 0xac, 0xad):
            packet.append(0xac)
        packet.append(byte)
    packet.append(0xad)
    if port.write(bytes(packet)) != len(packet):
        raise IOError("Incomplete Studio request.")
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
                    if subsystem not in response or method not in dict(fields(response[subsystem])):
                        raise ValueError("Studio refused the request. Unlock with Dot + U.")
                    return dict(fields(response[subsystem]))[method]
            else:
                frame.append(c)
            if frame is not None and len(frame) > 65536:
                raise ValueError("Oversized Studio response.")
    raise TimeoutError("Select USB with Dot + Z, close the Studio tab and retry.")


def read_layers(raw):
    layers = []
    for tag, layer in fields(raw):
        if tag != 1:
            continue
        attrs = dict(fields(layer))
        keys = []
        for tag, binding in fields(layer):
            if tag == 3:
                b = dict(fields(binding))
                n = b.get(1, 0)
                keys.append([(n >> 1) ^ -(n & 1), b.get(2, 0), b.get(3, 0)])
        if len(keys) != 52:
            raise ValueError("Unexpected key count.")
        layers.append(dict(id=attrs.get(1, 0), name=attrs.get(2, b"").decode(), bindings=keys))
    if not layers or len({x["id"] for x in layers}) != len(layers):
        raise ValueError("Invalid layer IDs.")
    return layers


def behavior_ids(data):
    for tag, val in fields(data):
        if tag != 1:
            continue
        if isinstance(val, int):
            yield val
        else:  # Also accept packed repeated uint32.
            n = shift = 0
            for byte in val:
                n |= (byte & 127) << shift
                if byte & 128:
                    shift += 7
                else:
                    yield n
                    n = shift = 0
                if shift > 28:
                    raise ValueError("Invalid behavior ID.")
            if shift:
                raise ValueError("Truncated behavior ID.")


class Session:
    def __init__(self, port):
        self.port = port
        self.seq = 0

    def query(self, subsystem, method, behavior=None):
        self.seq += 1
        return rpc(self.port, self.seq, subsystem, method, behavior)

    def change(self, method, value=1):
        if method not in (2, 4, 5):
            raise ValueError("Unsupported layout operation.")
        self.seq += 1
        return _request(self.port, self.seq, 5, method, value)

    def snapshot(self, expected):
        info = dict(fields(self.query(3, 1)))
        name = info[1].decode()
        if name != expected or name not in (DIRECT, RECEIVER):
            raise ValueError("Unexpected Studio device.")
        if self.query(3, 2) != 1:
            return None
        layers = read_layers(self.query(5, 1))
        ids = set(behavior_ids(self.query(4, 1)))
        names = {}
        for key in sorted(ids):
            if key > 0:
                detail = dict(fields(self.query(4, 2, key)))
                if detail.get(1) != key:
                    raise ValueError("Studio returned a different behavior.")
                names[key] = detail.get(2, b"").decode()
        serial = info.get(2, b"")
        identity = sha256(serial).hexdigest() if serial else None
        return dict(layers=layers, behaviors=names, controller=name, identity=identity)


def studio(port_name, expected=DIRECT):
    with studio_port(port_name) as port:
        time.sleep(0.15)
        return Session(port).snapshot(expected)


def read_layout(expected=None):
    endpoint = controller()
    name, port, path = endpoint
    if expected and endpoint != expected:
        raise ValueError("Controller changed. Read the keyboard again.")
    if not port:
        raise ValueError("Connect Hatsu Left or the receiver and close ZMK Studio.")
    result = studio(port, name)
    if result is None:
        raise UnlockRequired(name, port, path)
    return result


def apply_layout(port_name, original, draft, backup):
    from keymap import changes, validate
    validate(original, draft)
    edits = changes(original, draft)
    if not edits or not original.get("identity"):
        raise ValueError("Read this keyboard before applying a changed layout.")
    with studio_port(port_name) as port:
        time.sleep(.15)
        session = Session(port)
        current = session.snapshot(original["controller"])
        if current is None:
            raise UnlockRequired(original["controller"], port_name)
        if current != original:
            raise ValueError("Keyboard or layout changed. Export the draft and read again.")
        if session.query(5, 3) != 0:
            raise ValueError("Studio has pending changes. Resolve them before applying.")
        backup(original)
        try:
            for layer, pos, old, new in edits:
                key, a, b = new
                binding = field(1, key << 1) + field(2, a) + field(3, b)
                request = field(1, layer) + field(2, pos) + field(3, binding)
                if session.change(2, request) != 0:
                    raise ValueError(f"Firmware rejected position {pos + 1} on layer {layer}.")
            if read_layers(session.query(5, 1)) != draft["layers"]:
                raise ValueError("Staged bindings did not match the draft.")
        except Exception as error:
            try:
                if session.change(5) != 1 or read_layers(session.query(5, 1)) != original["layers"]:
                    raise ValueError("Discard unconfirmed.")
            except Exception:
                raise IOError("Could not confirm discard. Reconnect and check pending Studio changes.") from error
            raise ValueError(f"{error} Original layout verified.") from error
        # Never retry or discard after the save boundary. Storage may have changed.
        try:
            if dict(fields(session.change(4))) != {1: 1} or session.query(5, 3) != 0:
                raise ValueError("Storage did not confirm the save.")
            if read_layers(session.query(5, 1)) != draft["layers"]:
                raise ValueError("Saved layout differs.")
        except Exception as error:
            raise IOError("Save unconfirmed. Read the layout again before retrying.") from error
        return draft
