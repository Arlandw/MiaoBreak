#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
cd "$(west topdir)"
export ZEPHYR_BASE="$PWD/zephyr"
opts=(-DBUILD_VERSION=10ba6d0cb38b -DHATSU_COMPANION=ON)
mkdir -p dongle-src
git -C zmk archive 603bc3c75759ae59ead26d7e772f91157833a2e8 app | tar -x -C dongle-src
python3 -B "$src/actions_overlay.py" dongle-src
python3 -B "$src/receiver_overlay.py" dongle-src
cc -std=c11 -Wall -Wextra -Werror -I "$src/boards/angrymiao/hatsu" \
    "$src/tests/receiver_battery.c" -o ./receiver-battery-test
./receiver-battery-test
cc -std=c11 -Wall -Wextra -Werror -I "$src/boards/shields/hatsu_receiver" \
    "$src/tests/receiver_profiles.c" -o ./receiver-profiles-test
./receiver-profiles-test
python3 -B "$src/tests/actions_hooks.py" dongle-src
for side in left right; do
    role=satellite
    if [[ $side == right ]]; then role=satellite-right; fi
    west build -b "hatsu_$side" -d "dongle-$side" zmk/app -- "${opts[@]}" \
        -DHATSU_GAUGE_WAKE=ON -DHATSU_DIAGNOSTICS=ON -DHATSU_RADIO=ON \
        -DCONFIG_BT_CTLR_ADVANCED_FEATURES=y -DCONFIG_BT_CTLR_ASSERT_OVERHEAD_START=n \
        "-DKEYMAP_FILE=$src/profiles/peripheral.keymap" \
        "-DEXTRA_CONF_FILE=$src/profiles/$role.conf;$src/profiles/peripheral.conf"
done
# Reuse the board's CDC port. The full Studio snippet adds a second one.
west build -p always -b xiao_ble/nrf52840/zmk --shield hatsu_receiver \
    -d dongle-xiao dongle-src/app -- "${opts[@]}" -DHATSU_ACTIONS=ON -DHATSU_SLOT_STATUS=ON \
    "-DEXTRA_DTC_OVERLAY_FILE=$src/profiles/receiver-studio.overlay" \
    -DDTS_EXTRA_CPPFLAGS=-DZMK_BEHAVIORS_KEEP_ALL "-DKEYMAP_FILE=$src/profiles/actions.keymap" \
    "-DEXTRA_CONF_FILE=$src/profiles/enhanced.conf;$src/profiles/companion.conf;$PWD/dongle-src/app/snippets/studio-rpc-usb-uart/studio-rpc-usb-uart.conf"
python3 -B "$src/verify_dongle.py"
