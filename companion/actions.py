"""Direct controller profiles. HID report 4 v1, little endian, 27 payloads of 12 bytes."""
import struct
import time
from zlib import crc32

import device
from layout import USAGE, MEDIA

KEYS = {name: 0x70000 | k for k, name in USAGE.items() if k < 224}
KEYS.update({name: 0xc0000 | k for k, name in MEDIA.items()})
KEYS.update({"Left":0x70050, "Right":0x7004f, "Up":0x70052, "Down":0x70051,
             "VolumeUp":0xc00e9, "VolumeDown":0xc00ea, "Backspace":0x7002a})
MODS = ("Ctrl", "Shift", "Alt", "Win", "RCtrl", "RShift", "RAlt", "RWin")
NAMES = {v:k for k,v in KEYS.items()}
LOOKUP = {k.casefold():v for k,v in KEYS.items()}
MOD_BITS = {k.casefold():1 << (24+i) for i,k in enumerate(MODS)}
HEADER = struct.Struct("<IHHI")
MACRO = struct.Struct("<HH12I")
DANCE = struct.Struct("<HH3I")
COMBO = struct.Struct("<BBBBI")


def blank():
    return {"version":1, "mt":200, "lt":200, "macros":[["",30] for _ in range(4)],
            "dances":[["",200] for _ in range(4)], "combos":[[0,0,0,40,""] for _ in range(5)]}


def parse(token):
    parts = token.casefold().split("+")
    key = LOOKUP.get(parts[-1])
    if not key or (len(parts)>1 and key >> 16 != 7):
        raise ValueError(f"Unknown key or shortcut “{token}”. Try Ctrl+C or VolumeUp.")
    for mod in parts[:-1]:
        bit = MOD_BITS.get(mod)
        if not bit or key & bit:
            raise ValueError(f"Invalid modifier in “{token}”.")
        key |= bit
    return key


def describe(key):
    return "+".join([mod for i,mod in enumerate(MODS) if key & (1 << (24+i))]
                    + [NAMES[key & 0xffffff]])


def number(n, lo, hi):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError(f"Expected a number between {lo} and {hi}.")
    return n


def encode(p):
    if not isinstance(p, dict) or p.keys() != blank().keys():
        raise ValueError("Expected a Hatsu actions profile.")
    data = HEADER.pack(number(p["version"],1,1), number(p["mt"],75,600), number(p["lt"],75,600), 0)
    for name, fmt, limit, low, high in (("macros", MACRO,12,5,250), ("dances",DANCE,3,100,600)):
        if len(p[name]) != 4:
            raise ValueError("Expected four slots.")
        for i,(text,ms) in enumerate(p[name],1):
            keys = [parse(token) for token in text.split()]
            if len(keys)>limit or (name=="dances" and len(keys)==1):
                raise ValueError(f"Macro {i} allows 12 taps." if limit==12 else
                                 f"Dance {i} needs two or three taps, or leave it empty.")
            data += fmt.pack(number(ms,low,high),len(keys),*keys,*([0]*(limit-len(keys))))
    seen = set()
    if len(p["combos"]) != 5:
        raise ValueError("Expected five combo slots.")
    for i,(a,b,layer,ms,text) in enumerate(p["combos"],1):
        number(layer,0,1)
        number(ms,15,100)
        a,b = sorted((number(a,0,50),number(b,0,50)))
        if not (a or b or text):
            data += bytes(8)
            continue
        if a == b or 48 in (a,b) or (a,b,layer) in seen or not text:
            raise ValueError(f"Combo {i} needs a unique pair of non-Dot keys and an output.")
        seen.add((a,b,layer))
        data += COMBO.pack(a,b,layer,ms,parse(text))
    return data


def decode(data):
    if len(data)!=324:
        raise ValueError("Incomplete actions profile.")
    p = blank()
    p["version"],p["mt"],p["lt"],_ = HEADER.unpack_from(data)
    pos = HEADER.size
    for name,fmt in (("macros",MACRO),("dances",DANCE)):
        for i in range(4):
            ms,count,*keys = fmt.unpack_from(data,pos)
            pos += fmt.size
            p[name][i] = [" ".join(map(describe,keys[:count])),ms]
    for i in range(5):
        a,b,layer,ms,key = COMBO.unpack_from(data,pos)
        pos += COMBO.size
        if key:
            p["combos"][i] = [a,b,layer,ms,describe(key)]
    if encode(p) != data:
        raise ValueError("Invalid actions profile.")
    return p


class ActionsBusy(IOError):
    """The firmware declined the save before writing to storage."""


def transfer(dev, previous=None, draft=None):
    def send(op,index=0,payload=b""):
        packet = bytes((4,1,op,index)) + payload.ljust(12,b"\0")
        if dev.send_feature_report(packet)!=16:
            raise IOError("Incomplete actions transfer. Read again.")

    def get(index):
        msg = bytes(dev.get_feature_report(4,16))
        if not index and len(msg)==16 and msg[:4]==bytes((4,1,0,3)):
            raise ActionsBusy("Release the keys and let any macro finish, then save again.")
        if len(msg)!=16 or msg[:3]!=bytes((4,1,index)) or msg[3]>1 or (index and msg[3]):
            raise IOError("Actions unavailable. Check the unlock and read again.")
        return msg

    def read():
        send(0)
        status = get(0)
        if status[3]:
            raise IOError("Save in progress. Read again.")
        checksum, active = struct.unpack_from("<II",status,4)
        data = b""
        for i in range(1,28):
            send(0,i)
            data += get(i)[4:]
        if crc32(data)!=checksum:
            raise IOError("Profile changed during read. Read again.")
        return data, checksum!=active

    current,pending = read()
    if draft is not None:
        if previous!=current:
            raise ValueError("Keyboard actions changed. Read again before saving.")
        if draft!=current:
            decode(draft)
            for i in range(27):
                send(1,i+1,draft[i*12:i*12+12])
            send(2,0,struct.pack("<II",crc32(current),crc32(draft)))
            for _ in range(100):
                time.sleep(.03)
                if not get(0)[3]:
                    break
            else:
                raise IOError("Save still in progress. Read actions again to check the result.")
            current,pending = read()
            if current!=draft:
                raise IOError("Save could not be verified. Read again.")
    return decode(current),pending


def exchange(previous=None,draft=None,*,expected=None,with_path=False):
    name,port,path = device.controller()
    if name not in (device.DIRECT, device.RECEIVER) or not path:
        raise ValueError("Connect the receiver or Hatsu Left by USB, or select this paired PC with Dot + X.")
    if expected is not None and path != expected:
        raise ValueError("Controller or connection changed. Read actions again.")
    dev = device.feature_device(path)
    try:
        dev.open_path(path)
        raw = bytes(dev.get_feature_report(1,16))
        state = device.decode(raw)
        if not raw[11] & 8:
            raise ValueError(f"{name} needs firmware with live actions. You can still export a profile.")
        if not state["unlocked"]:
            raise device.UnlockRequired(name, port, path)
        if (draft is not None or name == device.RECEIVER) and not state["split"]:
            raise ValueError("Wake both halves before saving.")
        result = transfer(dev,previous,draft)
        return (*result,path) if with_path else result
    finally:
        dev.close()
