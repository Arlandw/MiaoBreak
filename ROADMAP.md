# Hatsu roadmap

## Private receiver preview

The XIAO owns the keymap. Both Hatsu halves stay on the existing satellite firmware.
The stock layout and the tested radio parameters are the defaults.

1. **Wireless reliability.** Retry a failed Bluetooth scan, show the two links separately,
   count disconnects and verify that sleeping halves reconnect without resetting bonds.
   Next, test poor signal, repeated USB restarts and overnight idle.
2. **Battery life and monitoring.** Show up to 24 hours of readings per receiver slot
   and compare seven days of measured discharge by confirmed radio mode.
   Compare battery drain over full charge cycles before changing defaults. Voltage history
   and reliable charging detection on satellites still need a telemetry channel.
3. **Performance.** Request Balanced, Performance or Endurance on the receiver.
   Check the negotiated parameters per link. Benchmark actual key latency and
   missed presses before making speed or runtime claims.
4. **Application keymaps.** Start with opt-in Windows foreground switching and
   four temporary sets of base-key substitutions. Test focus changes with held keys,
   USB reconnect and Companion exit before expanding to full layouts.
5. **Typing behaviors.** Add one-shot modifiers and an editable home-row preset.
   Validate rolls and shortcut chords on hardware. Investigate opposite-hand
   hold-tap rules, adaptive keys, leader sequences and dynamic macro recording.

## Later

6. **Multi-computer switching.** Name hosts, remember OS-specific modifier layouts
   and offer a previous-host shortcut. Verify that a switch releases held keys
   and never sends keystrokes to the wrong computer.
7. **System tray.** Optional startup, low-battery alerts, quick profile selection and
   background monitoring. Keep full keyboard use independent of Companion.
8. **Wireless firmware updates.** Research available flash, authenticated images,
   interrupted transfers and rollback. Require recovery testing on spare hardware
   before offering an update flow. Current updates still require USB.
9. **Standalone operation.** Investigate manually selecting Direct mode with separate
   pairing stores before attempting automatic failover. Today the receiver must stay powered.

OLED hardware is on hold. Existing lighting controls remain available.
