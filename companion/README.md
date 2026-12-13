# Hatsu Companion 0.4.0 preview for Windows

The XIAO preview recognizes **Hatsu Receiver** over USB. Connect one controller at a time.
Both satellites must be linked and Studio unlocked to apply lighting or sleep settings.
Battery slots follow pairing order. Detailed gauge history and the firmware updater are
Direct-only. Receiver mode still needs hardware testing. Keep the tested 0.3.2 app for Direct.

## Firmware updates

Choose **Recovery → Update firmware**. Close Studio, connect both USB data cables, and start with the right half. Leave both connected throughout each transfer.

1. Choose a half and a release. The bundled v1.1 recovery candidate includes the local recovery shortcuts, watchdog and battery diagnostics. The v1.0 Enhanced baseline lacks live Companion controls and the new recovery holds.
2. On the right, hold right Dot and backslash for three seconds. On the left, hold left Dot and Esc for three seconds. For older builds use left Dot with I or E respectively. Mount only one AM_HATSU drive at a time.
3. Wait for the review, or choose **Scan drive**. Check the half, USB serial and build. Scanning cannot flash the keyboard. **Install on right** or **Install on left** is the write confirmation. A matching image offers **Restart** by resending the identical application.
4. After the drive disappears, test both halves with `ajajaj`. A reconnect confirms that the application responded. For byte verification, choose **Verify last transfer**, enter the same bootloader again, scan and look for **Last transfer verified**. Restart that half before continuing.
5. Repeat for the left half with the same release. If a transfer is uncertain, keep the cable connected. Check the drive and backup before retrying. Companion never retries a write automatically.

**Previous backup** selects the latest different application saved by the updater for that USB serial and side. Use **Restore** to transfer only those application bytes. Settings, pairings and the bootloader are excluded. A restored application may interpret newer settings differently. **Backups** opens the local folder under `%LOCALAPPDATA%\Hatsu Companion\firmware-backups`. Keep these files private. Never copy CURRENT.UF2 to a keyboard.

**Local Direct pair** accepts a matching two-image folder with SHA256SUMS and application hashes recognized by this version of Companion. New builds require updated catalog entries. The updater refuses unidentified or partially written applications, legacy conversions, dongle firmware, conflicting devices and unsupported bootloaders. Use the separate recovery procedure for those cases.

## Battery diagnostics

Choose **Battery details** to start a local session. Existing Companion firmware can show cached percentages. Its right-side 0% report is ambiguous because the split transport also emits zero on disconnect. The graph leaves unconfirmed and unavailable values blank. A working split link alone does not confirm battery health.

With the optional diagnostics pair, the window requests read-only snapshots every 3.5 seconds over USB. The first two reads can be empty while the halves sample. The right responds via an encrypted Bluetooth characteristic. No diagnostics polling is requested while the window is closed. The ordinary firmware battery service runs independently.

VCELL is the CW2015 raw 14-bit reading, scaled by the specified 305 microvolts per count. SOC is the raw charge register divided by 256. Charger phase and power-good come from SGM41511 register 0x08. A phase indicates what the controller reports, not measured current. I²C failures, invalid ranges and charger identification errors appear separately. No setting, battery profile or charger register is written by the diagnostic read.

The chart switches between voltage and charge. History is stored under the Windows local app data folder for Hatsu Companion in battery/*.jsonl with a hashed USB path per device. The app keeps up to 2,880 records, sampling changes about every ten seconds, steady values every thirty seconds and status changes immediately. Export CSV includes local timestamps, raw values and errors. Data stays on the PC. Closing Battery details stops recording.

Build the separate diagnostics pair with the --diagnostics flag on build-companion.sh. Output goes to diagnostics-pair. These development files require hardware testing. Keep the previous working pair and private backups available.

The optional --gauge-wake build adds a startup check before sampling. It reads the CW2015 MODE byte at 0x0A. Only the exact sleep value 0xC0 permits a single zero-byte value write to that register, followed by readback. An unexpected mode or failed verification suppresses readings until normal mode is observed. Zero voltage invalidates the percentage too. The normal diagnostics poll remains read-only. Charger limits, gauge profiles, quick-start and reset commands are untouched. The output directory is gauge-wake-pair.

Run Hatsu.exe with its _internal folder alongside it. No installation, account or administrator rights are required. This is an unsigned local build. The app works offline. Open ZMK Studio launches the browser only when you choose it.

## On the v1.0 keyboard

Connect the left half over USB. The right half communicates with the left wirelessly. The first view shows the Enhanced reference, not a live layout. Select Base, Fn or Dot to explore all 52 positions. Click keys to inspect their legends, simulate ripple and reactive strikes, or hover over Fn for function lighting.

* **Lighting** previews the firmware patterns and four output colors. The output selector edits the color for that host. It does not switch keyboard output. Screen colors and intensity are illustrative. Load and save local JSON profiles. Show v1.0 key sequence explains how to recreate a profile manually, starting with a lighting reset.
* **Device** reads a snapshot over the existing Studio port. Close any Studio browser tab, select USB with Dot + Z, unlock with Dot + U and click Read layout. Dot is an outer bottom thumb key. Studio locks again after inactivity. The port is released after the read. Export layout JSON saves raw behavior IDs and parameters for reference. It cannot restore a keymap. Use Studio to edit bindings. Unknown behaviors may have abbreviated labels.
* **Recovery** opens the updater and offers separate read-only baseline checks, export identification and private backup tools.

## Optional companion firmware

The Direct Enhanced recovery candidate adds a USB feature report on the left and sends the sleep choice to the right. Keep v1.0 and private backups available. Neither image is for a receiver.

With that pair, the app polls battery levels, split status and settings over USB. A dash means unavailable. The right value is the last reported sample. Press Dot + U to allow writes and wake both halves. Apply sends the entire lighting and sleep profile to the left, reads back its settings and schedules storage. Allow three seconds before restarting. The right receives the timer on connection and reverts to 15 minutes on a cold boot until the next sync. Left confirmation does not prove the right received it. Selecting 5, 15, 30 or 60 minutes only affects battery operation.

## Building from source

From the repository root, use Python 3.11 on Windows.

    python -m venv .venv-companion
    .\.venv-companion\Scripts\python.exe -m pip install -r companion\requirements.txt
    .\.venv-companion\Scripts\python.exe -B companion\hatsu.py
    .\companion\build.ps1

The build tests the app and packages a portable directory under companion/dist/0.2.0/Hatsu. For the optional firmware, use the pinned west workspace described in the firmware guide. Run bash miaobreak/firmware/build-companion.sh from that workspace, adjusting the module path if necessary. The pair is written to companion-pair. The ordinary build script keeps the v1.0 USB interfaces.
