#!/usr/bin/env bash
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
cd "$(west topdir)"
export ZEPHYR_BASE="$PWD/zephyr"
cc -std=c11 -Wall -Wextra -Werror -I "$src/boards/angrymiao/hatsu" \
    "$src/tests/recovery.c" -o ./hatsu-recovery-test
./hatsu-recovery-test
opts=(-DBUILD_VERSION=10ba6d0cb38b -DHATSU_COMPANION=ON)
variant=companion
if [[ ${1:-} == --gauge-wake || ${1:-} == --radio ]]; then
    variant=gauge-wake
    if [[ $1 == --radio ]]; then
        variant=radio
        opts+=(-DHATSU_RADIO=ON -DCONFIG_BT_CTLR_ADVANCED_FEATURES=y
               -DCONFIG_BT_CTLR_ASSERT_OVERHEAD_START=n)
    fi
    cc -std=c11 -Wall -Wextra -Werror -I "$src/boards/angrymiao/hatsu" \
        "$src/tests/gauge_wake.c" -o ./hatsu-gauge-test
    ./hatsu-gauge-test
    opts+=(-DHATSU_DIAGNOSTICS=ON -DHATSU_GAUGE_WAKE=ON)
elif [[ ${1:-} == --diagnostics ]]; then
    variant=diagnostics
    opts+=(-DHATSU_DIAGNOSTICS=ON)
fi
west build -b hatsu_left -S studio-rpc-usb-uart -d "$variant-left" zmk/app -- "${opts[@]}" \
    "-DKEYMAP_FILE=$src/profiles/enhanced.keymap" \
    "-DEXTRA_CONF_FILE=$src/profiles/enhanced.conf;$src/profiles/central.conf;$src/profiles/companion.conf"
west build -b hatsu_right -d "$variant-right" zmk/app -- "${opts[@]}"
python3 -B "$src/verify_companion.py" "$variant"
if [[ $variant == radio ]]; then
    python3 -B "$src/tests/preflight_pairs.py"
fi
