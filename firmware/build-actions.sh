#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
cd "$(west topdir)"
export ZEPHYR_BASE="$PWD/zephyr"
mkdir -p actions-src
git -C zmk archive 603bc3c75759ae59ead26d7e772f91157833a2e8 app | tar -x -C actions-src
python3 -B "$src/actions_overlay.py"
python3 -B "$src/tests/actions_hooks.py"
west build -b hatsu_left -S studio-rpc-usb-uart -d actions-left actions-src/app -- \
    -DBUILD_VERSION=10ba6d0cb38b -DHATSU_COMPANION=ON -DHATSU_ACTIONS=ON \
    -DHATSU_RADIO=ON -DCONFIG_BT_CTLR_ADVANCED_FEATURES=y -DCONFIG_BT_CTLR_ASSERT_OVERHEAD_START=n \
    -DHATSU_DIAGNOSTICS=ON -DHATSU_GAUGE_WAKE=ON \
    "-DKEYMAP_FILE=$src/profiles/actions.keymap" \
    "-DEXTRA_CONF_FILE=$src/profiles/enhanced.conf;$src/profiles/central.conf;$src/profiles/companion.conf"
python3 -B "$src/verify_companion.py" actions
