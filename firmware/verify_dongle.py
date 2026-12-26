"""Verify the Enhanced XIAO and both satellite builds, offline."""
import argparse
from hashlib import sha256
from pathlib import Path
from verify import check, verify, package_output

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--check-only", action="store_true")
args = parser.parse_args()
images, maps = {}, set()
for name, role in (("left", "satellite"), ("right", "satellite-right"), ("xiao", "receiver")):
    root = Path("dongle-" + name)
    receiver = role == "receiver"
    raw, matrix = verify(root, role, "enhanced" if receiver else "stock")
    maps.add(matrix)
    config = (root / "zephyr/.config").read_text().splitlines()
    symbols = (root / "zephyr/zmk.map").read_text()
    check(("CONFIG_USB_HID_DEVICE_COUNT=2" in config) == receiver, "USB HID interfaces")
    check(("hatsu_apply" in symbols) == receiver, "Companion settings owner")
    for symbol in ("hatsu_actions_init", "hatsu_timing", "hatsu_macros", "hatsu_dances",
                   "actions_set", "hatsu_combos", "hatsu_combos_idle", "hatsu_timing_idle",
                   "hatsu_dances_idle"):
        check((symbol in symbols) == receiver, symbol)
    check(("hatsu_sleep_select" in symbols) != receiver, "Satellite sleep commands")
    if receiver:
        check("CONFIG_BT_BUF_CMD_TX_COUNT=3" in config, "Receiver HCI command buffers")
        check("CONFIG_ZMK_SPLIT_BLE_CENTRAL_POSITION_QUEUE_SIZE=64" in config,
              "Receiver key release queue")
        dts = (root / "zephyr/zephyr.dts").read_text()
        check(dts.count('compatible = "zephyr,cdc-acm-uart";') == 1 and
              "zmk,studio-rpc-uart = &board_cdc_acm_uart;" in dts, "Single Studio port")
        check("CONFIG_UART_INTERRUPT_DRIVEN=y" in config, "Studio UART interrupts")
        for slot in range(1, 5):
            for name in ("Macro", "Dance"):
                check(dts.count(f'display-name = "Hatsu {name} {slot}"') == 1, "Missing action slot")
        order = [symbols.index(f"zmk_event_sub_{name}zmk_position_state_changed")
                 for name in ("combo", "behavior_tap_dance", "keymap")]
        check(order == sorted(order), "Receiver action listener order")
        check('CONFIG_USB_DEVICE_PRODUCT="Hatsu Receiver"' in config, "USB product")
        check("hatsu_slot_update" in symbols and "hatsu_remote_battery" not in symbols,
              "Missing receiver slot tracking")
        for hook in ("retry_scan", "hatsu_rx_retry", "hatsu_rx_link", "hatsu_rx_key",
                     "hatsu_rx_set", "hatsu_rx_report", "bt_conn_le_param_update"):
            check(".text." + hook in symbols, "Missing " + hook)
    else:
        check("__wrap_lll_preempt_calc" in symbols and "CONFIG_BT_ASSERT=y" in config,
              "Satellite radio timing")
        check("zz_hatsu_diagnostics" in symbols and "hatsu_measure" in symbols, "Satellite gauge")
        check("HATSU_GAUGE_WAKE=1" in (root / "build.ninja").read_text(), "Gauge wake")
    images[root.name + ".uf2"] = raw
check(len(maps) == 1, "Mismatched physical layouts")
manifest = "".join(f"{sha256(raw).hexdigest()}  {name}\n" for name, raw in images.items())
if not args.check_only:
    package_output(Path("dongle-preview"), images, manifest)
print(manifest)
