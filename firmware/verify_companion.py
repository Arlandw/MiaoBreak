"""Check the two experimental Direct Enhanced builds in their own build tree."""
from hashlib import sha256
import argparse
from pathlib import Path
from verify import verify, check, package_output

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("variant", nargs="?", default="companion",
                    choices=("companion", "diagnostics", "gauge-wake", "radio", "actions", "wireless"))
parser.add_argument("--check-only", action="store_true", help="Validate builds without writing a pair")
args = parser.parse_args()
variant = args.variant
out = Path(variant + "-pair")
images = {}
maps = set()
for side in ("left", "right"):
    root = Path("radio-right" if variant in ("actions","wireless") and side == "right" else variant + "-" + side)
    raw, transform = verify(root, side, "enhanced" if side == "left" else "stock",
                            wireless=variant == "wireless" and side == "left")
    maps.add(transform)
    config = (root / "zephyr/.config").read_text()
    symbols = (root / "zephyr/zmk.map").read_text()
    check(("CONFIG_USB_HID_DEVICE_COUNT=2" in config) == (side == "left"), "USB HID count")
    check(("hatsu_apply" in symbols) == (side == "left"), "Companion role")
    check("hatsu_sleep_select" in symbols, "Sleep synchronization")
    diag = variant != "companion"
    check(("HATSU_GAUGE_WAKE=1" in (root / "build.ninja").read_text()) ==
          (variant in ("gauge-wake", "radio", "actions", "wireless")), "Gauge wake build flag")
    if variant == "wireless":
        for feature in ("ZMK_STUDIO_TRANSPORT_BLE","ZMK_STUDIO_TRANSPORT_UART","ZMK_STUDIO_LOCKING",
                        "ZMK_STUDIO_LOCK_ON_DISCONNECT","BT_GATT_SERVICE_CHANGED"):
            if side == "left":
                check("CONFIG_"+feature+"=y" in config,feature)
        check(("zz_hatsu_wireless" in symbols)==(side=="left"), "Wireless role")
    if variant in ("actions","wireless"):
        for hook in ("hatsu_actions_init", "hatsu_timing", "hatsu_macros", "hatsu_dances", "actions_set",
                     "hatsu_combos", "hatsu_combos_idle", "hatsu_timing_idle", "hatsu_dances_idle"):
            check((hook in symbols) == (side == "left"), hook)
        if side == "right":
            check(sha256(raw).hexdigest() == "906bdd699f833675f4885fc9b39eedc7043f1a5075b9f260cc60b071f1dc8f65",
                  "Direct Actions requires the verified RC1 right")
        else:
            dts = (root / "zephyr/zephyr.dts").read_text()
            for slot in range(1,5):
                for name in ("Macro", "Dance"):
                    check(dts.count(f'display-name = "Hatsu {name} {slot}"') == 1, "Missing action slot")
            order = [symbols.index(f"zmk_event_sub_{name}zmk_position_state_changed")
                     for name in ("hatsu_recovery", "combo", "behavior_tap_dance", "keymap")]
            check(order == sorted(order), "Recovery must run before action listeners")
    if variant in ("radio", "actions", "wireless"):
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
