# Hatsu Direct Enhanced v1.1

[Downloads and checksums](https://github.com/Arlandw/MiaoBreak/releases/tag/v1.1) · [Companion manual](https://github.com/Arlandw/MiaoBreak/blob/v1.1/companion/README.md)

Edit all 52 keys across Base, Fn and Dot in **Hatsu Companion 0.5.4**. Save a macro, change a combo or adjust tap timing and try it immediately. The left controller stores and runs the actions. Close Companion and keep using them over USB or Bluetooth.

## Live actions

Connect Hatsu Left over USB. Close browser Studio, tap Dot + Z for USB, then Dot + U to unlock. Dot is an outer bottom thumb key. Choose **Edit keymap → Read keyboard**. Export the layout before making changes.

In **Advanced actions**, choose **Read actions** and export your current actions separately. Release the keys before saving. If a gesture or macro is still running, let it finish and save again. No restart is required on v1.1.

| Feature | Try it |
| --- | --- |
| Macros | Enter `Ctrl+C Alt+Tab Ctrl+V`. Four slots support up to 12 taps each, with a 5–250 ms gap. |
| Combos | Press F and G together for Escape. Five two-key pairs support Base or Fn and a 15–100 ms window. Dot keys are reserved. |
| Tap dance | Set `Esc Tab Shift+Tab` for one, two or three taps. Four slots each have a 100–600 ms timer. |
| Hold-tap | Tap for a key or hold for a modifier or layer. Mod-Tap and Layer-Tap have independent 75–600 ms timers, both initially 200 ms. |

These examples are optional. Slots start empty. Assign a saved macro or dance to a key in **Edit keymap**, then **Review & apply**. For dual-role keys, choose a keyboard action and select its hold behavior. Combos use physical positions directly. Avoid storing passwords in macros. Exported profiles are plain text.

## Upgrade a working ZMK Hatsu

Use this release only on the 52-key Angry Miao Hatsu with the AM_HATSU UF2 bootloader. Factory conversion is separate. Keep erase scripts away from a working board. These are application images. Neither includes a bootloader.

- **Already on v1.1 RC1?** The right image is unchanged. Update only the left.
- **Coming from v1.0 Enhanced?** Update the right first, confirm it reconnects, then update the left.
- **Already on the tested live preview?** Both images match. No firmware write is needed.
- **Unrecognized firmware, swapped halves or an uncertain backup?** Stop before writing.

Use **Recovery → Update firmware → Direct Enhanced / v1.1** in Companion on Windows. Keep both USB data cables connected. Open one bootloader at a time. Confirm the side and installed image before choosing Install. Companion verifies a private backup before writing. Use **Verify last transfer** for a separate readback. Close the updater before copying files manually.

### Manual update

1. Extract the firmware ZIP and run `python -B check.py` in its directory. In a repository checkout use `python -B firmware/releases/v1.1/check.py`. This checks both images offline.
2. On a working split, hold left Dot and tap I for the right bootloader or E for the left. On recovery-capable firmware the local holds below also work.
3. Both drives are named AM_HATSU. Copy CURRENT.UF2 and INFO_UF2.TXT to a separate private folder for each side. CURRENT.UF2 may contain pairing data. Run `python -B check.py "path/to/CURRENT.UF2"` on the private copy. Stop if the side or firmware is uncertain.
4. Copy only `actions-right.uf2` to the identified right or `actions-left.uf2` to the identified left. Skip matching applications. On a matching mounted drive use Companion’s Restart option to exit. Never write CURRENT.UF2 back.
5. Wait for reconnection and type `ajajaj` after each update. Check both halves, lighting and Bluetooth. The first wake tap on each sleeping half may be consumed.

## Controls and recovery

- **Fn** shifts layers while held. **FnSW** latches the other layer. **Dot + U** unlocks editing. ZMK Studio is still supported.
- **Dot + Z / X** selects USB / Bluetooth. **Dot + Tab / A / S** selects one of three Bluetooth slots. A three-second hold clears that slot’s bond.
- **Dot + P** shows charge. Companion shows per-half battery history, voltage and charging diagnostics. Select 5, 15, 30 or 60 minutes of inactivity before deep sleep on battery.
- **Dot + H / J / K** selects Function, Wave or Off. **Dot + M / comma / period / slash** selects Ripple, Rain, Breathing or Reactive. Use the bracket keys with Dot for brightness, R for tint, T for palette and Y for speed.
- **Local recovery** works even if the split link is down. With USB connected to that half, hold left Dot + Esc or right Dot + backslash for three seconds. For an ordinary local restart hold left Dot + W or right Dot + O for three seconds. The watchdog also monitors both work queues.
- **Rollback** starts with removing assignments to behaviors missing from the older version. Export both profiles first. Use **Previous backup** for the same controller, or follow the [v1.0 baseline guide](https://github.com/Arlandw/MiaoBreak/blob/v1.1/firmware/releases/v1.0/README.md). Application rollback does not restore settings or bonds.

## Verification

On a physical Hatsu, split typing, live macros, two-key combos, single/double/triple tap dance and Mod-Tap timing changes passed. The original profile was restored without a restart. Layer-Tap has a separate timer and offline coverage. Its physical timing test is still outstanding. Windows is the primary platform. The Linux x86-64 package passed offline tests only. macOS is source-only for this release.
