# Hatsu Direct Wireless v1.2

[Downloads and checksums](https://github.com/Arlandw/MiaoBreak/releases/tag/v1.2) · [Companion manual](https://github.com/Arlandw/MiaoBreak/blob/v1.2/companion/README.md)

**Edit over Bluetooth on Windows.** Hatsu Companion 0.6.1 can remap keys, edit actions, adjust lighting and sleep, and read both batteries through your existing paired connection. No additional receiver is needed. USB editing is still available. Firmware installation and recovery require USB.

Already running v1.1? **Update the left half only.** The right application is byte-for-byte identical to v1.1. If you installed the tested v1.2 preview, check the image before updating. Matching images can stay installed.

## Connect wirelessly

1. Pair Hatsu Left in Windows if needed. Disconnect left USB. On the left half hold the bottom-left thumb key (Dot) and tap X to select Bluetooth. Confirm typing on the paired PC.
2. Open Companion and check for **Bluetooth**. Tap Dot + U to unlock, then choose **Edit keymap → Read keyboard**. Export the layout and actions separately before editing.
3. Review and apply your edits. Try a key immediately. The keyboard retains the layout after Companion closes.
4. For lighting and sleep, wait for the three-second countdown. **Verified on keyboard** means the active settings matched a fresh read from the same device. After any interrupted save, read again before retrying.

## Live actions

For USB editing, connect Hatsu Left. Close browser Studio, tap Dot + Z for USB, then Dot + U to unlock. Dot is an outer bottom thumb key. Choose **Edit keymap → Read keyboard**. Browser ZMK Studio uses USB.

In **Advanced actions**, choose **Read actions** and export your current actions separately. Release the keys before saving. If a gesture or macro is still running, let it finish and save again. No restart is required on v1.2.

| Feature | Try it |
| --- | --- |
| Macros | Enter `Ctrl+C Alt+Tab Ctrl+V`. Four slots support up to 12 taps each, with a 5–250 ms gap. |
| Combos | Press F and G together for Escape. Five two-key pairs support Base or Fn and a 15–100 ms window. Dot keys are reserved. |
| Tap dance | Set `Esc Tab Shift+Tab` for one, two or three taps. Four slots each have a 100–600 ms timer. |
| Hold-tap | Tap for a key or hold for a modifier or layer. Mod-Tap and Layer-Tap have independent 75–600 ms timers, both initially 200 ms. |

These examples are optional. Slots start empty. Assign a saved macro or dance to a key in **Edit keymap**, then **Review & apply**. For dual-role keys, choose a keyboard action and select its hold behavior. Combos use physical positions directly. Avoid storing passwords in macros. Exported profiles are plain text.

## Upgrade a working ZMK Hatsu

Use this release only on the 52-key Angry Miao Hatsu with the AM_HATSU UF2 bootloader. Factory conversion is separate. Keep erase scripts away from a working board. These are application images. Neither includes a bootloader.

- **From v1.1 or v1.1 RC1** choose **Recovery > Update firmware > Wireless / v1.2** in Windows Companion. Confirm Left. Connect left USB, hold left Dot + Esc for three seconds, then release. Let Companion check the side and installed image. Install only if needed.
- **From v1.0 Enhanced** install **Direct Enhanced / v1.1** on the right first. Test J, then follow the left instructions above. For manual installation, use the included right image.
- **Unknown firmware or uncertain side** stop before writing. If the keyboard still runs factory firmware, see the [conversion guide](https://www.miaobreak.com/docs/install-guide.html).

Companion verifies a private backup before writing. Open one bootloader at a time and keep the data cable connected. Use **Verify last transfer** for a separate readback. Close the updater before copying files manually.

### Manual update

1. Extract the firmware ZIP and run `python -B check.py` in its directory. In a repository checkout use `python -B firmware/releases/v1.2/check.py`. This checks both images offline.
2. On a working split, hold left Dot and tap I for the right bootloader or E for the left. On recovery-capable firmware the local holds below also work.
3. Both drives are named AM_HATSU. Copy CURRENT.UF2 and INFO_UF2.TXT to a separate private folder for each side. CURRENT.UF2 may contain pairing data. Run `python -B check.py "path/to/CURRENT.UF2"` on the private copy. Stop if the side or firmware is uncertain.
4. Copy only `wireless-right.uf2` to the identified right or `wireless-left.uf2` to the identified left. Skip matching applications. On a matching mounted drive use Companion’s Restart option to exit. Never write CURRENT.UF2 back.
5. Wait for reconnection and type `ajajaj` after each update. Check both halves, lighting and Bluetooth. The first wake tap on each sleeping half may be consumed.

## Controls and recovery

- **Fn** shifts layers while held. **FnSW** latches the other layer. **Dot + U** unlocks editing. ZMK Studio is still supported.
- **Dot + Z / X** selects USB / Bluetooth. **Dot + Tab / A / S** selects one of three Bluetooth slots. A three-second hold clears that slot’s bond.
- **Dot + P** shows charge. Companion shows per-half battery history, voltage and charging diagnostics. Select 5, 15, 30 or 60 minutes of inactivity before deep sleep on battery.
- **Dot + H / J / K** selects Function, Wave or Off. **Dot + M / comma / period / slash** selects Ripple, Rain, Breathing or Reactive. Use the bracket keys with Dot for brightness, R for tint, T for palette and Y for speed.
- **Local recovery** works even if the split link is down. With USB connected to that half, hold left Dot + Esc or right Dot + backslash for three seconds. For an ordinary local restart hold left Dot + W or right Dot + O for three seconds. The watchdog also monitors both work queues.
- **Rollback** starts with removing assignments to behaviors missing from the older version. Export both profiles first. Use **Previous backup** for the same controller, or follow the [v1.0 baseline guide](https://github.com/Arlandw/MiaoBreak/blob/v1.2/firmware/releases/v1.0/README.md). Application rollback does not restore settings or bonds.

## Verification

On a physical Hatsu paired to Windows we swapped A and J over Bluetooth, confirmed typing and restored the layout. A macro, single/double/triple tap dance and a two-key combo produced the expected output. Both hold-tap timers reported the new active values and were restored to 200 ms. We tested wireless timing configuration by readback. Physical Layer-Tap timing remains unmeasured.

Wave and five-minute sleep survived a restart. After the idle disconnect both halves woke and typed wirelessly. Companion then restored Reactive and 15-minute sleep. Linux x86-64 is experimental with offline USB tests only. macOS is source-only. Bluetooth editing is Windows-only.
