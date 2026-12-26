# Hatsu USB receiver v1.0

The two halves talk wirelessly to a Seeed Studio XIAO nRF52840 plugged into the computer. The XIAO stores the layout, sends keystrokes over USB and runs ZMK Studio. Keep it plugged in while typing. You can move the receiver between computers.

**Want to keep using Bluetooth directly with a laptop, phone or tablet?** Stay on [Direct v1.2](https://github.com/Arlandw/MiaoBreak/releases/tag/v1.2). Companion 0.7 works with Direct too. Changing between Direct and receiver mode requires replacing the firmware on both halves.

## Before you start

This procedure starts with a working **52-key Hatsu on Direct v1.2** and the Angry Miao UF2 bootloader on both halves. For a factory keyboard start with the [installation guide](https://www.miaobreak.com/docs/install-guide.html). Keep a second keyboard available.

1. Download and extract [Direct v1.2](https://github.com/Arlandw/MiaoBreak/releases/download/v1.2/hatsu-v1.2.zip) for rollback. Run its `python -B check.py`. Keep this folder separate from the receiver kit.
2. In Companion export your keymap, actions and lighting separately. The XIAO starts with its own settings. Close Companion and ZMK Studio.
3. In the extracted **receiver** folder run `python -B check.py` (use `python3` on macOS or Linux). Expect **All three files verified**. This checks the applications without writing anything. Stop on any error.

## Install the three files

Use data cables. Open **one bootloader drive at a time**. Keep the USB connection in place until each transfer finishes and the drive disappears. Never copy an entire folder or a CURRENT.UF2 backup onto a drive.

1. **XIAO first.** Use a dedicated Seeed Studio XIAO nRF52840 with its compatible UF2 bootloader. Double-press its reset button. The tested board reported `Seeed_XIAO_nRF52840_Sense` in INFO_UF2.TXT with bootloader 0.6.1. Stop if you cannot confirm the board and 0x27000 application layout. Save the original files privately. Copy **dongle-xiao.uf2** to the XIAO drive only. Confirm that Hatsu Receiver appears over USB. Leave it powered.
2. **Right half.** Connect its data cable. Hold right Dot and the top-right backslash key for three seconds, then release. From AM_HATSU copy CURRENT.UF2 and INFO_UF2.TXT into a private folder named right. In the receiver folder run `python -B check.py --side right "path/to/right/CURRENT.UF2"` with your actual backup path. Continue only if it identifies the right half and names **dongle-right.uf2**. Copy just that file to AM_HATSU. Allow time to pair, then test J in an empty document.
3. **Left half.** Connect its data cable. Hold left Dot and Esc for three seconds, then release. Back up the two files in a separate left folder. Run `python -B check.py --side left "path/to/left/CURRENT.UF2"`. Confirm the left half and **dongle-left.uf2** before copying that file. After restart, unplug the halves' data cables, leave the XIAO connected and type `ajajaj`.

The checker rejects unknown builds, a mismatched side or an occupied receiver settings bank on first conversion. Stop if it cannot confirm a transfer. Keep backups private because they can contain pairing data. Do not run the factory erase tools.

## Using Companion

Open Companion 0.7 and look for **Hatsu Receiver**. Wake each half, hold the left Dot thumb key, tap U and release both. Choose **Edit keymap → Read keyboard**. Review any imported changes before saving. Studio and Companion connect to the XIAO over USB. The halves' USB ports handle power and local recovery.

**Battery & radio** lists the two halves in pairing order. Balanced is the startup mode. Performance and Endurance change the requested Bluetooth link settings until the receiver restarts. The seven-day comparison records confirmed settings while Companion runs. Charging and usage patterns affect the readings. Measure on battery power. Windows also supports optional app-specific remaps while Companion runs.

## Return to Direct

Unplug the XIAO and close Companion. Use the same local recovery holds, one half at a time, and save fresh backups separately. Run this kit's side check for each backup. For rollback, expect **already matches Receiver v1.0** on the half being reverted. Copy the verified **wireless-right.uf2** from the separate Direct v1.2 folder to the right, then **wireless-left.uf2** to the left. If a half is already on Direct v1.2, leave it alone. Reconnect the left over USB, select Dot + Z and test both halves.

The Direct and receiver settings occupy different banks. The Companion Direct updater does not switch modes. If the board identity, backup or transfer is unclear, stop before another write.
