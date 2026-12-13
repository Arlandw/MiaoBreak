"""Check the two experimental Direct Enhanced builds in their own build tree."""
from hashlib import sha256
import argparse
from pathlib import Path
from verify import verify, check, package_output

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("variant", nargs="?", default="companion",
                    choices=("companion", "diagnostics", "gauge-wake", "radio"))
parser.add_argument("--check-only", action="store_true", help="Validate builds without writing a pair")
args = parser.parse_args()
variant = args.variant
out = Path(variant + "-pair")
images = {}
maps = set()
for side in ("left", "right"):
    root = Path(variant + "-" + side)
    raw, transform = verify(root, side, "enhanced" if side == "left" else "stock")
    maps.add(transform)
    config = (root / "zephyr/.config").read_text()
    symbols = (root / "zephyr/zmk.map").read_text()
    check(("CONFIG_USB_HID_DEVICE_COUNT=2" in config) == (side == "left"), "USB HID count")
    check(("hatsu_apply" in symbols) == (side == "left"), "Companion role")
    check("hatsu_sleep_select" in symbols, "Sleep synchronization")
    diag = variant != "companion"
    check(("HATSU_GAUGE_WAKE=1" in (root / "build.ninja").read_text()) ==
          (variant in ("gauge-wake", "radio")), "Gauge wake build flag")
    if variant == "radio":
        check("# CONFIG_BT_CTLR_ASSERT_OVERHEAD_START is not set" in config, "Late radio event policy")
        check("CONFIG_BT_ASSERT=y" in config, "Bluetooth assertions")
        check("__wrap_lll_preempt_calc" in symbols and "CONFIG_BT_CTLR_XTAL_ADVANCED=y" in config,
              "Radio timing counter")
    check(("hatsu_measure" in symbols) == diag, "Gauge diagnostics")
    check(("hatsu_diagnostics" in symbols) == diag, "Diagnostic transport")
    images[f"{variant}-{side}.uf2"] = raw
check(len(maps) == 1, "Matrix mismatch")
manifest = "".join(f"{sha256(raw).hexdigest()}  {name}\n" for name, raw in images.items())
if not args.check_only:
    package_output(out, images, manifest)
print(manifest)
