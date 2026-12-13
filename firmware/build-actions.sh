#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
cd "$(west topdir)"
export ZEPHYR_BASE="$PWD/zephyr"
variant=actions
opts=()
if [[ ${1:-} == --wireless ]]; then
    variant=wireless
    opts=(-DHATSU_WIRELESS=ON -DCONFIG_ZMK_STUDIO_TRANSPORT_BLE=y
          -DCONFIG_BT_RX_STACK_SIZE=4096
          -DCONFIG_ZMK_STUDIO_RPC_RX_BUF_SIZE=256 -DCONFIG_ZMK_STUDIO_RPC_TX_BUF_SIZE=256)
fi
mkdir -p "$variant-src"
git -C zmk archive 603bc3c75759ae59ead26d7e772f91157833a2e8 app | tar -x -C "$variant-src"
python3 -B "$src/actions_overlay.py" "$variant-src"
python3 -B "$src/tests/actions_hooks.py" "$variant-src"
if [[ $variant == wireless ]]; then
    cp "$src/boards/angrymiao/hatsu/wireless.c" wireless-src/app/src/studio/gatt_rpc_transport.c
fi
west build -b hatsu_left -S studio-rpc-usb-uart -d "$variant-left" "$variant-src/app" -- "${opts[@]}" \
    -DBUILD_VERSION=10ba6d0cb38b -DHATSU_COMPANION=ON -DHATSU_ACTIONS=ON \
    -DHATSU_RADIO=ON -DCONFIG_BT_CTLR_ADVANCED_FEATURES=y -DCONFIG_BT_CTLR_ASSERT_OVERHEAD_START=n \
    -DHATSU_DIAGNOSTICS=ON -DHATSU_GAUGE_WAKE=ON \
    "-DKEYMAP_FILE=$src/profiles/actions.keymap" \
    "-DEXTRA_CONF_FILE=$src/profiles/enhanced.conf;$src/profiles/central.conf;$src/profiles/companion.conf"
python3 -B "$src/verify_companion.py" "$variant"
