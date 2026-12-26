# Hatsu Companion 0.7.0

Companion works with the left half in Direct mode or with a XIAO USB receiver.
If you already use Direct v1.2, you can update the app without flashing the keyboard.
Connect only the controller you want to edit and close any ZMK Studio tab.

* **Unlock Hatsu** shows the key sequence when the keyboard is locked. Hold Dot
  on the left thumb cluster, tap U and release both keys. The guide closes when
  the controller confirms the unlock. A waiting read resumes automatically.
  For changes, review your draft and click the save or apply button again.
  Cancel keeps your draft. With reduced motion enabled, numbered keys show the order.
* **Battery & radio** records on this computer while Companion is open or
  minimized, even with the panel closed. Quitting stops logging. Slots follow
  pairing order. The 24-hour graph includes older readings with no known mode.
  Each receiver has a separate SQLite file under the local app data folder.
* **By mode** shows seven days of battery use for each slot. Only intervals
  where the link matches the requested mode count. The comparison adds up
  measured time and percentage points lost across sessions. It skips mode
  transitions, reconnects, missing levels, gaps of 65 seconds or more and
  rising levels. Current drain uses just the latest continuous stretch.
  Rates appear after 30 measured minutes and a two-point drop. For a fair
  comparison, use battery power. The receiver can't tell when a charger is
  holding a battery steady. No automatic mode changes are made.
* Disconnect counts include normal sleep. The counters restart on power loss
  and wrap after 255.
* **Radio mode** requires both halves awake and Dot + U. Balanced starts at a
  7.5 ms connection interval with 30 events of peripheral latency. Performance
  requests 7.5 ms and zero skipped events. Endurance requests 30 ms and nine events.
  The displayed measurements can take several seconds to settle. These are link
  parameters, not end-to-end typing latency. Replugging restores Balanced.
* **Device → App profiles** on Windows stores rules on this PC. Map up to five
  plain base keys per profile. Home row mods and other hold-tap bindings keep their
  normal behavior. Save and start after Dot + U. Only uploaded slots
  can be selected after Studio locks. Closing the dialog keeps switching active.
  Stop switching or quit Companion to return to the default map. If Companion
  stops responding, the active overlay expires in three seconds. A brief USB
  error during selection gets one retry with the current foreground app.
  A key already
  down retains its original release behavior. After a receiver restart, unlock
  and start again. Test with a blank document before relying on shortcuts.
* **Edit keymap** offers additional typing behaviors. Inspect the draft before
  applying. The home-row preset is optional and changes how overlapping presses behave.

## Using a USB receiver

Connect the XIAO by USB and disconnect the left half's USB data cable while editing.
The receiver stores its own layout and actions. It does not import settings from the left half.
Wake both satellites and press Dot + U before editing. Battery slots follow pairing order.
The receiver uses USB for Companion and Studio. Bluetooth editing, voltage history and the
firmware updater are available only in Direct mode. The earlier two-port XIAO preview
does not support live actions or automatic Studio port selection.

If the radio report is unavailable, Companion still shows the base battery
and connection information. Radio mode changes require a confirmed readback.
For receiver recovery, double-press the physical reset button on the XIAO.
The keyboard's local bootloader shortcuts are for the keyboard halves only.

## Wireless Direct on Windows

When you apply lighting or sleep settings, keep the keyboard connected through the three-second countdown. **Verified on keyboard** means a fresh read from the same keyboard matched the complete profile. The firmware reports active settings. To check persistence, read again after restarting the keyboard. If verification fails, Companion keeps your preview and never automatically retries a write.

Wireless editing requires the v1.2 left application and the existing v1.1 right. Keep a v1.1 rollback and export your layout and actions before updating. Firmware transfers, bootloader operations and rollback still require USB.

1. In Recovery → Update firmware choose **Wireless / v1.2**. Confirm Left and follow the USB backup and verification steps below. Leave the right on v1.1.
2. Use the Hatsu Bluetooth slot already paired with this PC. Disconnect left USB and tap **Dot + X**. Confirm that typing works. Companion looks for a single connected, paired **Hatsu Left**. It does not pair devices. USB takes priority when attached.
3. Check for **Bluetooth** in the header. Press **Dot + U** on the keyboard, choose **Edit keymap → Read keyboard** and export the layout. Try a small change, review and apply, then read back. You can also use **Advanced actions**, lighting, sleep and battery details over this link.
4. Switching computers, disconnecting or leaving Studio idle can lock editing. Unlock again before making changes. If a transfer is interrupted, reconnect and read back before retrying. If the service is missing after an update, reconnect Bluetooth or use USB and Dot + Z.

Wireless editing uses Companion's own Bluetooth service on the existing keyboard connection. Browser Studio remains available over USB. The instructions below also cover stable Direct v1.1 over USB.

Windows is the hardware-tested platform. Linux x86-64 is experimental. macOS is available from source only.

## Running Companion

Use the package for your operating system. The app works offline. Keep the full extracted directory together.

- **Windows** Run Hatsu.exe alongside its _internal folder.
- **macOS** See the native build instructions below. No macOS binary is included in this release.
- **Linux** Extract the x86-64 archive on a Linux filesystem and run `./Hatsu/Hatsu` from the extraction directory as your normal user. The build targets Ubuntu 24.04. Use a graphical session with Wayland or X11. On minimal Ubuntu X11 installations, install the missing Qt dependencies with `sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-shape0 libxcb-util1 libxcb-xkb1 libxkbcommon-x11-0`.

For Linux USB access on a desktop with systemd-logind, run these two commands once from the extraction directory, then unplug and reconnect the USB data cable. The rule grants the active local session access to Hatsu Studio and the vendor settings interface. It excludes the typing interface. Never run Companion as root.

    sudo install -m 0644 Hatsu/70-hatsu-companion.rules /etc/udev/rules.d/
    sudo udevadm control --reload-rules

To test a new platform, start with the keyboard in normal mode. Connect only Hatsu Left via USB, confirm that the app reports the split link, and compare the battery readings. Close the browser Studio tab and use Dot + Z followed by Dot + U to read the layout. This requires no new firmware on a keyboard already running Direct v1.1 RC1.

The macOS and Linux updater paths are experimental. They have synthetic disk tests only. Use the hardware-tested Windows workflow for updates until physical USB validation is complete. On macOS or Linux, mount the FAT volume and choose **Scan drive** manually. Linux requires lsblk and sysfs. The app checks USB ancestry, the mounted device, the board, the installed image and the selected half. If it cannot confirm the mapping, it refuses the transfer.

## Edit your keymap

1. Close any browser Studio tab. Select a paired Windows PC with Dot + X on v1.2, or connect Hatsu Left by USB and press Dot + Z. Press Dot + U to unlock, then select **Edit keymap → Read keyboard**. The first view without a read is an offline Enhanced draft.
2. Choose Base, Fn or Dot. Click a key and search for its replacement. Double-click an action or select **Assign to key**. For a keyboard action, the menu below the list offers modifiers, Mod-Tap and Layer-Tap when supported. Drag one key onto another to swap the two assignments on that layer.
3. Amber marks show edits. Use Undo, Redo or Revert to revise the draft. **Enhanced defaults** loads the three v1.1 RC1 Enhanced layers locally. It does not reset firmware, Bluetooth bonds or lighting. **Export** saves a named JSON profile. **Import** maps behaviors by name and leaves the result in the draft for review.
4. Choose **Review & apply**. Check the old and new assignments, release the keys and choose **Save**. Unlock again with Dot + U if needed. The editor verifies the controller and original layout, checks for pending Studio changes, and creates a local JSON backup in **Backups**. It stages only edited bindings, compares them with the draft, saves and reads them back. No firmware flash is needed.
5. If a save cannot be confirmed, keep the backup, reconnect and read again. Resolve pending edits in Studio before retrying. Restore a previous layout by importing its backup, reviewing and saving it.

Offline edits carry over to corresponding positions on the first read. Unedited keys stay as configured on the device. The editor supports the three main Hatsu layers and preserves additional layers. The Direct Enhanced firmware has no mouse behavior. The picker offers mouse buttons only when the connected firmware advertises them. Keymap writes and restoration were tested on Windows.

## Advanced actions on Direct

Open **Edit keymap → Advanced actions**. You can draft and export an actions JSON on any version.
Live actions work on v1.1 and v1.2. Choose **Wireless / v1.2** on Windows for Bluetooth editing. If you already have v1.1 RC1, only the left firmware changes.
The right half uses the same verified image as RC1.

1. Press Dot + U and select **Read actions**. Export your existing profile before replacing it.
2. Edit the tabs below or import a saved actions file. Actions and layout files are separate.
3. Release the keys, choose **Save actions**, review the changed slots and confirm. Direct v1.1 activates the settings immediately. If a gesture or macro is still running, wait for it to finish and save again. Older Direct Actions firmware still requires left Dot + W when prompted.
4. Choose **Read keyboard**. Assign **Hatsu Macro 1–4** or **Hatsu Dance 1–4**
   to a key and use **Review & apply**. Combos and timing work without separate assignments.
   Clear those slot assignments before rolling back to older firmware.

| Tab | Controls |
| --- | --- |
| Macros | Four sequences of up to 12 taps with a 5–250 ms gap. Try `Ctrl+C Alt+Tab Ctrl+V`. |
| Combos | Five physical pairs on Base or Fn. Choose a 15–100 ms window and a single output such as `Ctrl+Z`. Both Dot keys are reserved. |
| Tap dance | Four slots with two or three outputs and 100–600 ms between taps. Try `Esc Tab Shift+Tab`. |
| Hold-tap | Mod-Tap and Layer-Tap each accept 75–600 ms. Both default to 200 ms. Host pairing is unchanged. |

Sequences use space-separated key names. Use `Space`, `Enter`, `Bksp`, `Left`, `F1`, `Play` or `VolumeUp`.
Letters are physical keys. Use `Shift+A` for a capital A on a US layout. Avoid storing passwords in macros.
Exported profiles are plain text. Empty slots do nothing.

## Firmware updates for complete pairs

Choose **Recovery → Update firmware**. Close Studio, connect both USB data cables, and start with the right half. Leave both connected throughout each transfer.

1. Choose a half and a release. Direct Enhanced v1.1 includes the local recovery shortcuts, watchdog and battery diagnostics. The v1.0 Enhanced baseline lacks live Companion controls and the new recovery holds.
2. On the right, hold right Dot and backslash for three seconds. On the left, hold left Dot and Esc for three seconds. For older builds use left Dot with I or E respectively. Mount only one AM_HATSU drive at a time.
3. Wait for the review, or choose **Scan drive**. Check the half, USB serial and build. Scanning cannot flash the keyboard. **Install on right** or **Install on left** is the write confirmation. A matching image offers **Restart** by resending the identical application.
4. After the drive disappears, test both halves with `ajajaj`. A reconnect confirms that the application responded. For byte verification, choose **Verify last transfer**, enter the same bootloader again, scan and look for **Last transfer verified**. Restart that half before continuing.
5. Repeat for the left half with the same release. If a transfer is uncertain, keep the cable connected. Check the drive and backup before retrying. Companion never retries a write automatically.

**Previous backup** selects the latest different application saved by the updater for that USB serial and side. Use **Restore** to transfer only those application bytes. Settings, pairings and the bootloader are excluded. A restored application may interpret newer settings differently. **Backups** opens the firmware-backups directory under the app data folder. The defaults are `%LOCALAPPDATA%\Hatsu Companion` on Windows, `~/Library/Application Support/Hatsu Companion` on macOS and `~/.local/share/Hatsu Companion` on Linux. Keep these files private. Never copy CURRENT.UF2 to a keyboard.

**Local Direct pair** accepts a matching two-image folder with SHA256SUMS and application hashes recognized by this version of Companion. New builds require updated catalog entries. The updater refuses unidentified or partially written applications, legacy conversions, dongle firmware, conflicting devices and unsupported bootloaders. Use the separate recovery procedure for those cases.

## Battery diagnostics

Choose **Battery details** to start a local session. Existing Companion firmware can show cached percentages. Its right-side 0% report is ambiguous because the split transport also emits zero on disconnect. The graph leaves unconfirmed and unavailable values blank. A working split link alone does not confirm battery health.

With Direct Enhanced v1.1, the window requests read-only snapshots every 3.5 seconds over USB. The first two reads can be empty while the halves sample. The right responds via an encrypted Bluetooth characteristic. No diagnostics polling is requested while the window is closed. The ordinary firmware battery service runs independently.

VCELL is the CW2015 raw 14-bit reading, scaled by the specified 305 microvolts per count. SOC is the raw charge register divided by 256. Charger phase and power-good come from SGM41511 register 0x08. A phase indicates what the controller reports, not measured current. I²C failures, invalid ranges and charger identification errors appear separately. No setting, battery profile or charger register is written by the diagnostic read.

The chart switches between voltage and charge. History is stored under the local app data folder for Hatsu Companion in battery/*.jsonl with a hashed USB path per device. The app keeps up to 2,880 records, sampling changes about every ten seconds, steady values every thirty seconds and status changes immediately. Export CSV includes local timestamps, raw values and errors. Data stays on this computer. Closing Battery details stops recording.

Build the separate diagnostics pair with the --diagnostics flag on build-companion.sh. Output goes to diagnostics-pair. These development files require hardware testing. Keep the previous working pair and private backups available.

The optional --gauge-wake build adds a startup check before sampling. It reads the CW2015 MODE byte at 0x0A. Only the exact sleep value 0xC0 permits a single zero-byte value write to that register, followed by readback. An unexpected mode or failed verification suppresses readings until normal mode is observed. Zero voltage invalidates the percentage too. The normal diagnostics poll remains read-only. Charger limits, gauge profiles, quick-start and reset commands are untouched. The output directory is gauge-wake-pair.

## On the v1.0 keyboard

Connect the left half over USB. The right half communicates with the left wirelessly. The first view shows the Enhanced reference, not a live layout. Select Base, Fn or Dot to explore all 52 positions. Click keys to inspect their legends, simulate ripple and reactive strikes, or hover over Fn for function lighting.

* **Lighting** previews the firmware patterns and four output colors. The output selector edits the color for that host. It does not switch keyboard output. Screen colors and intensity are illustrative. Load and save local JSON profiles. Show v1.0 key sequence explains how to recreate a profile manually, starting with a lighting reset.
* **Device** reads a snapshot over the existing Studio port. **Edit keymap** opens the same built-in editor as the keyboard view. Dot is an outer bottom thumb key. Studio locks again after inactivity. The port is released after each operation.
* **Recovery** opens the updater and offers separate read-only baseline checks, export identification and private backup tools.

## Lighting and sleep on v1.1 and v1.2

Direct Enhanced v1.1 adds a USB feature report on the left and sends the sleep choice to the right. Keep v1.0 and private backups available. Neither image is for a receiver.

With that pair, the app polls battery levels, split status and settings over USB. A dash means unavailable. The right value is the last reported sample. Press Dot + U to allow writes and wake both halves. Apply sends the entire lighting and sleep profile to the left, reads back its settings and schedules storage. Wait for the countdown and readback before restarting. The right receives the timer on connection and reverts to 15 minutes on a cold boot until the next sync. Left confirmation does not prove the right received it. Selecting 5, 15, 30 or 60 minutes only affects battery operation.

## Building from source

From the repository root, use Python 3.11 on Windows.

    python -m venv .venv-companion
    .\.venv-companion\Scripts\python.exe -m pip install -r companion\requirements.txt
    .\.venv-companion\Scripts\python.exe -B companion\hatsu.py
    .\companion\build.ps1

On macOS or Linux use a native Python 3.11 or 3.12 interpreter. Build on the target platform from the repository root.

    python3 -m venv .venv-companion
    source .venv-companion/bin/activate
    python -m pip install -r companion/requirements.txt
    bash companion/build-unix.sh

The build runs unit tests and a packaged UI self-test. The Unix build writes an archive and checksum under `companion/dist/0.7.0/`. Verify the local archive from that directory using `shasum -a 256 -c *.zip.sha256` on macOS or `sha256sum -c *.tar.gz.sha256` on Linux. No bootloader drive or keyboard is needed for the self-test.
