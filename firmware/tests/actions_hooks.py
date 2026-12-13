"""Compile the generated ZMK action hooks with host storage and exercise live slot reuse."""
from pathlib import Path
import subprocess
import tempfile
import sys

src = Path(sys.argv[1] if len(sys.argv)>1 else "actions-src") / "app/src"
board = Path(__file__).resolve().parents[1] / "boards/angrymiao/hatsu"
combo = (src / "combo.c").read_text()

def tail(name, marker):
    text = (src / f"behaviors/behavior_{name}.c").read_text()
    return text[text.index(marker):]

hooks = (
    combo[combo.index("static int initialize_combo("):combo.index("static bool combo_active_on_layer(")]
    + combo[combo.index("bool hatsu_combos_idle("):]
    + tail("tap_dance", "bool hatsu_dances_idle(")
    + tail("hold_tap", "bool hatsu_timing_idle(")
    + tail("macro", "void hatsu_macros(")
)
with tempfile.TemporaryDirectory() as tmp:
    Path(tmp,"hooks.inc").write_text(hooks)
    exe = Path(tmp,"actions-hooks")
    subprocess.run(["cc","-std=c11","-Wall","-Werror","-I",tmp,"-I",board,
                    Path(__file__).with_suffix(".c"),"-o",exe],check=True)
    subprocess.run([exe],check=True)
