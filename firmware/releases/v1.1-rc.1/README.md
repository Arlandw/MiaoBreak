# Hatsu Direct Enhanced v1.1-rc.1

Frozen locally on 2026-12-13 with Windows Companion 0.3.2. The two UF2 files are the tested application images. This folder can be selected as a local Direct pair. A working keyboard already running these images needs no update.

The left half owns the keymap, USB, Studio and Companion. The right connects to the left. Both halves support local recovery, battery gauge wake, configurable sleep and the lighting engine. Hold the outer Dot thumb key and Esc on the left or Dot and backslash on the right for three seconds with that half connected by USB to enter its bootloader.

Hardware checks included split typing, sleep and wake, local recovery, transfer readback and restart. The right updater check ran on an earlier Companion build. The left restart passed on 0.3.2 after the Windows drive-removal fix. No destructive recovery test was performed on this pair. The original intermittent freeze has no proven root cause.

Run `sha256sum -c SHA256SUMS.all` here to check both application images, the portable Windows package and the workspace source snapshot. The shorter `SHA256SUMS` covers just the UF2 pair for Companion. Extract the full Windows package before launching Hatsu.exe. The snapshot includes the firmware manifest and Companion sources, without SDKs, dependency checkouts or personal device backups. The installed binary is authoritative for 0.3.2 because UI work continued after it was packaged.

The experimental receiver build is separate. Keep this pair available for Direct rollback. Application images do not back up Bluetooth bonds or Studio settings.
