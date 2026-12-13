# Hatsu radio timing test

Build with `bash firmware/build-companion.sh --radio` in the pinned west
workspace. This variant keeps the Companion gauge wake and diagnostics.
Both halves keep Bluetooth assertions enabled. Only the late preparation
assertion is disabled. Zephyr cancels the missed radio event and can
prepare the next one. Repeated misses can still disconnect the link.

The original freeze had no crash trace. A steady light with loss of the
split is consistent with a CPU halt. It does not identify the cause.

## Read the counters

With the left on USB, run `python companion/radio.py` in the Companion
environment. No Studio unlock is needed. Vendor feature report 3 returns
`03 48 52 01`, followed by left and right samples. Each sample holds
little-endian uptime in seconds (32 bits) and late preparations since boot
(16 bits, saturated at 65535). All ones means no recent peer sample.
The first request schedules a read over the encrypted split. The right
sample may lag by up to 3.5 seconds. No counters are written to flash.

Record a baseline, type on both halves and cycle right USB with the
battery connected. Check typing, uptime and counters again. A counter
increase with uninterrupted uptime shows the controller handled a late
event. A zero count leaves the timing hypothesis unconfirmed. Uptime
starts over on cold boot or wake from system off. Keep sleep testing
separate from power transitions.

The counter wraps the pinned Nordic controller's `lll_preempt_calc`.
Recheck its signature and call sites on Zephyr upgrades. The wrapper
returns the original decision unchanged.
