"""Adapt only the receiver's private copy of the pinned split transport."""
from pathlib import Path
import sys

path = Path(sys.argv[1]) / "app/src/split/bluetooth/central.c"
source = path.read_text()


def replace(old, new, count=1):
    global source
    if source.count(old) != count:
        raise ValueError(f"Unexpected split transport source: {old}")
    source = source.replace(old, new)


# A disconnect is not a BAS sample. Do not send a synthetic 0 to the BLE
# proxy or index the battery array with an unrelated host's connection.
start = source.index("#if IS_ENABLED(CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING)",
                     source.index("static void split_central_disconnected("))
end = source.index("#endif // IS_ENABLED(CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING)", start)
end = source.index("\n", end) + 1
block = source[start:end]
if ".level = 0," not in block or block.count("k_msgq_put(") != 1 or len(block) > 800:
    raise ValueError("Unexpected disconnect event")
replace(block, "")

# Update the HID snapshot inline, independent of the bounded ZMK event queue.
replace("int release_peripheral_slot(int index) {",
        '#include "receiver_battery.h"\n\nint release_peripheral_slot(int index) {')
replace("slot->state = PERIPHERAL_SLOT_STATE_OPEN;",
        "hatsu_slot_update(index, HATSU_OFFLINE);\n    slot->state = PERIPHERAL_SLOT_STATE_OPEN;")
replace("peripherals[idx].state = PERIPHERAL_SLOT_STATE_CONNECTED;",
        "hatsu_slot_update(idx, HATSU_WAITING);\n    peripherals[idx].state = PERIPHERAL_SLOT_STATE_CONNECTED;")
sample = "uint8_t battery_level = ((uint8_t *)data)[0];"
replace(sample, sample + """
    if (battery_level > 100) {
        return BT_GATT_ITER_CONTINUE;
    }
    hatsu_slot_update(peripheral_slot_index_for_conn(conn), battery_level);""", 2)
replace("static bool is_scanning = false;", """static bool is_scanning = false;
#include "receiver.h"
static void retry_scan(struct k_work *work) {
    start_scanning();
}
static K_WORK_DELAYABLE_DEFINE(scan_retry, retry_scan);""")
replace('LOG_ERR("Scanning failed to start (err %d)", err);', """is_scanning = false;
        hatsu_rx_retry();
        k_work_reschedule(&scan_retry, K_SECONDS(2));
        LOG_ERR("Scanning failed to start (err %d)", err);""")
path.write_text(source)

path = path.parents[2] / "keymap.c"
source = path.read_text()
replace("#include <zmk/keymap.h>", '#include <zmk/keymap.h>\n#include "receiver.h"')
invoke = "return zmk_behavior_invoke_binding(binding, event, pressed);"
replace(invoke, """if (layer_id == 0 && position < 52 && binding && binding->behavior_dev &&
        !strcmp(binding->behavior_dev, DEVICE_DT_NAME(DT_NODELABEL(kp)))) {
        struct zmk_behavior_binding mapped = *binding;
        mapped.param1 = hatsu_rx_key(position, binding->param1, pressed);
        return zmk_behavior_invoke_binding(&mapped, event, pressed);
    }
    """ + invoke)
path.write_text(source)
