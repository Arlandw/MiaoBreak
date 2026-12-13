#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
cd "$(west topdir)"
export ZEPHYR_BASE="$PWD/zephyr"
opts=(-DBUILD_VERSION=10ba6d0cb38b -DHATSU_COMPANION=ON)
for side in left right; do
    role=satellite
    if [[ $side == right ]]; then role=satellite-right; fi
    west build -b "hatsu_$side" -d "dongle-$side" zmk/app -- "${opts[@]}" \
        -DHATSU_GAUGE_WAKE=ON -DHATSU_DIAGNOSTICS=ON \
        "-DKEYMAP_FILE=$src/profiles/peripheral.keymap" \
        "-DEXTRA_CONF_FILE=$src/profiles/$role.conf;$src/profiles/peripheral.conf"
done
west build -b xiao_ble/nrf52840/zmk --shield hatsu_receiver -S studio-rpc-usb-uart \
    -d dongle-xiao zmk/app -- "${opts[@]}" "-DKEYMAP_FILE=$src/profiles/enhanced.keymap" \
    "-DEXTRA_CONF_FILE=$src/profiles/enhanced.conf;$src/profiles/companion.conf"
python3 -B "$src/verify_dongle.py"
