"""Local Hatsu drafts. Numeric behavior IDs never cross controllers in a profile."""
from copy import deepcopy
import json
from datetime import datetime
from layout import USAGE, MEDIA, FX

# Three layers from the verified Direct Enhanced RC1 device tree.
DEFAULTS = (
    """
        kp,0x70029 kp,0x70014 kp,0x7001a kp,0x70008 kp,0x70015 kp,0x70017 kp,0x7001c kp,0x70018 kp,0x7000c kp,0x70012 kp,0x70013 kp,0x70031
        kp,0x7002b kp,0x70004 kp,0x70016 kp,0x70007 kp,0x70009 kp,0x7000a kp,0x7000b kp,0x7000d kp,0x7000e kp,0x7000f kp,0x70033 kp,0x70034
        fn kp,0x7001d kp,0x7001b kp,0x70006 kp,0x70019 kp,0x70005 kp,0x70011 kp,0x70010 kp,0x70036 kp,0x70037 kp,0x70038 fn
        kp,0x70039 fnsw kp,0x7002f kp,0x70030 kp,0x700e1 kp,0x7002c kp,0x70028 kp,0x7002a kp,0x700e2 kp,0x700e0 kp,0x700e4 kp,0x700e6
        mo,2 kp,0x7004c kp,0x700e7 mo,2""",
    """
        kp,0x7003a kp,0x7003b kp,0x7003c kp,0x7003d kp,0x7003e kp,0x7003f kp,0x70040 kp,0x70041 kp,0x70042 kp,0x70043 kp,0x70044 kp,0x70045
        kp,0x7001e kp,0x7001f kp,0x70020 kp,0x70021 kp,0x70022 kp,0x70023 kp,0x70024 kp,0x70025 kp,0x70026 kp,0x70027 kp,0x7002d kp,0x7002e
        trans kp,0x70035 kp,0x70046 kp,0x70049 kp,0x7004a kp,0x7004d kp,0x7004b kp,0x7004e kp,0x70076 kp,0x70052 kp,0x7004f trans
        trans trans kp,0x70050 kp,0x70051 trans trans trans trans trans trans trans trans
        trans trans trans trans""",
    """
        none ind,16 sys_reset bootloader ind,9 ind,7 ind,8 studio_unlock bootloader sys_reset ind,0 none
        host,0,0 host,1,1 host,2,2 kp,0xc00b6 kp,0xc00cd kp,0xc00b5 ind,3 ind,4 ind,5 ind,6 none none
        none out,1 out,2 caps_word kp,0xc00ea kp,0xc00e9 kp,0xc00e2 ind,10 ind,11 ind,12 ind,13 none
        none none ind,14 ind,15 none none none none none none none none
        trans none none trans""",
)
NAMES = dict(kp="Key Press", fn="Hatsu Fn", fnsw="Hatsu Fn Switch", mo="Momentary Layer",
             trans="Transparent", none="None", ind="Hatsu battery", sys_reset="Reset",
             bootloader="Bootloader", studio_unlock="Studio Unlock", host="Select / pair host",
             out="Output Selection", caps_word="Caps Word")
LAYERS = ("Base", "Function", "Hatsu controls")
MODS = ("Ctrl", "Shift", "Alt", "GUI", "Right Ctrl", "Right Shift", "Right Alt", "Right GUI")
# Physical Base positions and offsets from HID Left Control, outer fingers first on the left.
HOME_ROW = {13:3, 14:2, 15:1, 16:0, 19:4, 20:5, 21:6, 22:7}


def reference():
    names = dict(enumerate([*NAMES.values(), "Mod-Tap", "Layer-Tap", "Toggle Layer",
                            "Sticky Key", "Mouse Key Press", "Sticky Layer", "Key Repeat",
                            "Key Toggle", "Grave/Escape"], 1))
    template = dict(behaviors=names, layers=[dict(id=i, name=n) for i,n in enumerate(LAYERS)])
    return defaults(template)


def ids(snapshot):
    names = snapshot["behaviors"]
    return {v:k for k,v in names.items() if v and list(names.values()).count(v) == 1}


def defaults(snapshot):
    result = deepcopy(snapshot)
    table = ids(result)
    if [l["id"] for l in result["layers"]][:3] != [0,1,2]:
        raise ValueError("Enhanced defaults require Base, Function and Dot in their original order.")
    for layer, text in zip(result["layers"], DEFAULTS):
        keys = []
        for item in text.split():
            token,*params = item.split(",")
            name = NAMES[token]
            if name not in table:
                raise ValueError(f"Firmware lacks {name}.")
            keys.append([table[name], *[int(x,0) for x in params], *([0]*(2-len(params)))])
        layer["bindings"] = keys
    return result


def changes(before, after):
    return [(a["id"], i, old, new) for a,b in zip(before["layers"],after["layers"])
            for i,(old,new) in enumerate(zip(a["bindings"],b["bindings"])) if old != new]


def home_row_mods(snapshot):
    """Preview adding mirrored holds, or removing the complete preset. Keep the user's taps."""
    table = ids(snapshot)
    if "Mod-Tap" not in table or "Key Press" not in table or snapshot["layers"][0]["id"] != 0:
        raise ValueError("Home row mods require Base, Key Press and Mod-Tap.")
    kp, mt = table["Key Press"], table["Mod-Tap"]
    result = deepcopy(snapshot)
    keys = result["layers"][0]["bindings"]
    remove = all(keys[pos][:2] == [mt, 0x700e0 + mod] for pos,mod in HOME_ROW.items())
    for pos, mod in HOME_ROW.items():
        k, a, b = keys[pos]
        tap = b if remove else a
        if (not remove and (k != kp or b)) or tap >> 16 != 7 or (tap & 65535) not in USAGE or tap >= 0x700e0:
            raise ValueError(f"Base position {pos+1} has a custom action. Choose plain keys for the home row first.")
        keys[pos] = [kp, tap, 0] if remove else [mt, 0x700e0 + mod, tap]
    validate(snapshot, result)
    return result


def choices(snapshot):
    table = ids(snapshot)
    def items():
        for group, prefix in (("Macros","Macro"),("Tap dance","Dance")):
            for i in range(1,5):
                name = f"Hatsu {prefix} {i}"
                yield group, name, name, 0, 0
        for code, name in USAGE.items():
            verbose = {42:"Backspace", 76:"Delete", 79:"Right arrow", 80:"Left arrow",
                       81:"Down arrow", 82:"Up arrow", 57:"Caps Lock", 41:"Escape"}
            title = MODS[code-224] if 224 <= code < 232 else verbose.get(code, name)
            yield "Keyboard", title, "Key Press", 0x70000 | code, 0
        yield "Typing", "Repeat Key", "Key Repeat", 0, 0
        for name in ("Caps Word", "Grave/Escape"):
            yield "Typing", name, name, 0, 0
        for title, behavior in (("One-shot", "Sticky Key"), ("Toggle", "Key Toggle")):
            for i, mod in enumerate(MODS):
                yield "Typing", f"{title} {mod}", behavior, 0x700e0 + i, 0
        for code, name in MEDIA.items():
            title = {182:"Previous track",181:"Next track",205:"Play / pause",233:"Volume up",
                     234:"Volume down"}.get(code,name)
            yield "Media", title, "Key Press", 0xc0000 | code, 0
        for i in range(3):
            yield "Bluetooth", f"Host {i+1}  /  hold to pair", "Select / pair host", i, i
        for i, name in enumerate(("Toggle output", "USB", "Bluetooth")):
            yield "Bluetooth", name, "Output Selection", i, 0
        for i, name in enumerate(("Left click","Right click","Middle click","Back","Forward")):
            yield "Mouse", name, "Mouse Key Press", 1 << i, 0
        for i, name in enumerate(FX):
            if i not in (1,2):
                yield "Lighting", name, "Hatsu battery", i, 0
        for layer in snapshot["layers"]:
            for behavior in ("Momentary Layer", "Toggle Layer", "Sticky Layer"):
                yield "Layers", behavior.split()[0] + "  /  " + layer["name"], behavior, layer["id"], 0
        for behavior in ("Transparent","None","Hatsu Fn","Hatsu Fn Switch",
                         "Studio Unlock","Bootloader","Reset"):
            yield "Hatsu", behavior, behavior, 0, 0
    for group, title, name, a, b in items():
        if name in table:
            yield group, title, [table[name], a, b]


def validate(before, after):
    if (before["behaviors"] != after["behaviors"] or
            [(l["id"],l["name"]) for l in before["layers"]] !=
            [(l["id"],l["name"]) for l in after["layers"]] or
            any(len(l["bindings"]) != 52 for l in after["layers"])):
        raise ValueError("The layer structure changed.")
    allowed = {tuple(b) for _,_,b in choices(before)}
    allowed.update(tuple(b) for l in before["layers"] for b in l["bindings"])
    names = before["behaviors"]
    for _,_,_,binding in changes(before,after):
        if len(binding) != 3 or any(type(v) is not int or not 0 <= v <= 0xffffffff for v in binding):
            raise ValueError("Invalid key parameters.")
        k,a,b = binding
        name = names.get(k)
        if not k or not name:
            raise ValueError("Unknown behavior.")
        if tuple(binding) in allowed:
            continue
        tap = b >> 16 == 7 and (b & 65535) in USAGE
        if tap and ((name == "Mod-Tap" and 0x700e0 <= a <= 0x700e7)
                    or (name == "Layer-Tap" and a in [l["id"] for l in before["layers"]])):
            continue
        if name == "Key Press" and not b and (k, a & 0xffffff, 0) in allowed:
            continue
        raise ValueError(f"Unsupported assignment for {name}.")
    # Keep an unlock route available on the three-layer Hatsu.
    def route(s):
        layers = {l["id"]:l["bindings"] for l in s["layers"]}
        if 0 not in layers or 2 not in layers:
            return False
        return any(names.get(k) == "Momentary Layer" and a == 2 and
                   any(j != pos and names.get(key[0]) == "Studio Unlock"
                       for j,key in enumerate(layers[2]))
                   for pos,(k,a,_) in enumerate(layers[0]))
    if route(before) and not route(after):
        raise ValueError("Keep a Base key for the Dot layer and a separate Studio Unlock key.")


def profile(snapshot):
    return dict(format="hatsu.layout.2", layers=snapshot["layers"], behaviors=snapshot["behaviors"])


def load_profile(before, data):
    if data["format"] not in ("hatsu.layout.1","hatsu.layout.2"):
        raise ValueError("Select a Companion layout profile.")
    result = deepcopy(before)
    table = ids(before)
    if len(data["layers"]) != len(result["layers"]):
        raise ValueError("Profile layer count differs.")
    for i,(src,dst) in enumerate(zip(data["layers"],result["layers"])):
        if src.get("id",i) != dst["id"]:
            raise ValueError("Profile layer order differs.")
        dst["bindings"] = [[table[data["behaviors"][str(k)]],a,b] for k,a,b in src["bindings"]]
    validate(before,result)
    return result


def rebase(original, draft, live):
    """Carry only offline edits forward. Keep every unrelated live key intact."""
    result = deepcopy(live)
    table = ids(live)
    layers = {l["id"]:l for l in result["layers"]}
    for layer, pos, _, (k,a,b) in changes(original,draft):
        name = original["behaviors"][k]
        if name not in table or layer not in layers:
            raise ValueError(f"Cannot carry {name} to this keyboard. Export your draft first.")
        layers[layer]["bindings"][pos] = [table[name],a,b]
    validate(live,result)
    return result


def backup(root, snapshot):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / datetime.now().strftime("layout-%Y%m%d-%H%M%S-%f.json")
    with path.open("x", encoding="utf8") as out:
        json.dump(profile(snapshot),out,indent=2)
    if load_profile(snapshot, json.loads(path.read_text(encoding="utf8"))) != snapshot:
        raise IOError("Could not verify layout backup.")
    return path
