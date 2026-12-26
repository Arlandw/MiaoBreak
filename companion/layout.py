"""Convert the key usages and behavior metadata read over Studio to short legends."""
import string

USAGE = dict(enumerate(string.ascii_uppercase + "1234567890", 4))
USAGE.update(enumerate(["Enter", "Esc", "Bksp", "Tab", "Space", "-", "=", "[", "]", "\\", "#",
                         ";", "'", "Grave", ",", ".", "/", "Caps"], 40))
USAGE.update(enumerate([f"F{i}" for i in range(1,13)], 58))
USAGE.update(enumerate(["Prt","Scrl","Pause","Ins","Home","PgUp","Del","End","PgDn","→","←","↓","↑"],70))
USAGE.update(enumerate(["Ctrl","Shift","Alt","Win"]*2,224))
USAGE[101] = "App"
USAGE[118] = "Menu"
MEDIA = {182:"Prev",181:"Next",205:"Play",226:"Mute",233:"Vol+",234:"Vol−"}
FX = ("Power", "On", "Off", "Fn", "Wave", "Off", "Test", "Palette", "Speed", "Tint",
      "Ripple", "Rain", "Breath", "React", "Dim", "Bright", "Reset")
SHORT = {"Caps Word":"Word","Hatsu Fn":"Fn","Hatsu Fn Switch":"Fn⇅","None":"–",
         "Studio Unlock":"Studio","Reset":"Restart","Transparent":"▽",
         "Key Repeat":"Repeat","Grave/Escape":"Esc/`"}
MOD_SHORT = ("C","S","A","G","RC","RS","RA","RG")


def label(names, binding):
    key, arg, extra = binding
    name = names.get(key, "")
    if name.startswith("Hatsu Macro "):
        return "M"+name[-1]
    if name.startswith("Hatsu Dance "):
        return "TD"+name[-1]
    if name in ("Sticky Key", "Key Toggle") and 0x700e0 <= arg <= 0x700e7:
        return ("1×" if name == "Sticky Key" else "⇅") + MOD_SHORT[arg-0x700e0]
    if name in ("Mod-Tap", "Layer-Tap"):
        hold = MOD_SHORT[arg % 8] if name == "Mod-Tap" else f"L{arg}"
        return f"{hold}/{USAGE.get(extra & 65535, '?')}"
    if name == "Mouse Key Press":
        return f"M{arg.bit_length()}"
    if name in ("Toggle Layer", "Sticky Layer"):
        return f"{name[0]}L{arg}"
    if name == "Key Press":
        table = {7: USAGE, 12: MEDIA}.get(arg >> 16 & 255, {})
        return ("+" if arg >> 24 else "") + table.get(arg & 65535, f"#{arg & 65535}")
    if name == "Hatsu battery" and arg < len(FX):
        return FX[arg]
    if name == "Momentary Layer":
        return "Dot" if arg == 2 else f"L{arg}"
    if name == "Select / pair host":
        return f"BT{arg+1}"
    if name == "Bootloader":
        return "Boot"
    if name == "Output Selection":
        return {1:"USB", 2:"BLE", 0:"Toggle"}.get(arg,"Out")
    return SHORT.get(name, name[:6] or f"#{key}")


def legends(snapshot):
    return [[label(snapshot["behaviors"], b) for b in layer["bindings"]]
            for layer in snapshot["layers"]]
