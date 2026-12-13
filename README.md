# MiaoBreak · Full ZMK on the Hatsu

**Direct Wireless v1.2** lets you edit all 52 keys on the Angry Miao Hatsu over Bluetooth from a paired Windows PC. Save a remap, try it immediately and close Companion. The keyboard runs your layout, macros, combos and tap dances on its own.

![Hatsu split keyboard with graphite shells and mint light bars](site/hatsu.svg)

**[Download v1.2](https://github.com/Arlandw/MiaoBreak/releases/download/v1.2/hatsu-v1.2.zip)** · [Companion for Windows](https://github.com/Arlandw/MiaoBreak/releases/download/v1.2/Hatsu-Companion-0.6.1-Windows-x86_64.zip) · [Experimental Linux package](https://github.com/Arlandw/MiaoBreak/releases/download/v1.2/Hatsu-Companion-0.6.1-Linux-x86_64.tar.gz) · [Release notes and checksums](https://github.com/Arlandw/MiaoBreak/releases/tag/v1.2)

This release is for keyboards already running ZMK with the Angry Miao UF2 bootloader. The left half handles USB, Bluetooth and ZMK Studio. The right half connects wirelessly to the left.

**Already on v1.1?** Update only the left half over USB. In Windows Companion choose **Recovery → Update firmware → Wireless / v1.2**. From v1.0, update the right to v1.1 first. See the [update and recovery guide](firmware/releases/v1.2/README.md). The [v1.1 downloads](https://github.com/Arlandw/MiaoBreak/releases/tag/v1.1) remain available.

> [!WARNING]
> The scripts in `flashing/` erase the controller. Keep them away from a working ZMK installation.

## Hatsu Companion 0.6.1

On Windows, unplug left USB, tap **Dot + X** to use the paired Bluetooth connection and **Dot + U** to unlock. Choose **Edit keymap → Read keyboard**. Drag keys to swap them, review the edits and apply. For USB, connect the left half and select **Dot + Z** before unlocking. [ZMK Studio](https://zmk.studio/) still works over USB.

**Apply to Hatsu** starts a three-second countdown for lighting and sleep. Companion reads the profile again from the same keyboard before displaying **Verified on keyboard**. Windows supports both transports. Linux is experimental and USB-only. macOS is source-only with USB.

Open **Advanced actions → Read actions** for the onboard settings. These examples are optional and slots start empty.

| Feature | What you can configure |
| --- | --- |
| Macros | Four sequences of up to 12 taps, including shortcuts and media keys. Set a 5–250 ms gap. |
| Combos | Five pairs on Base or Fn. Press F + G together for Escape within a 15–100 ms window. |
| Tap dance | Four keys with single, double and triple tap outputs. Set a 100–600 ms window per slot. |
| Hold-tap | Tap for a key, hold for a modifier or layer. Adjust Mod-Tap and Layer-Tap independently from 75 to 600 ms. |
| Lighting | Function, Wave, Ripple, Rain, Breathing, Reactive and Off. Adjust brightness, speed, palette and per-output colors. |
| Battery and sleep | Per-half diagnostics, voltage and charge history, CSV export and 5, 15, 30 or 60 minute sleep timers. |
| Recovery | Verified private backups, side checks, transfer readback, rollback and independent USB bootloader shortcuts. |

Assign macros and dances to keys after saving the slots. Export your actions separately from your layout. See the [Companion manual](companion/README.md) or [explore the keyboard](https://www.miaobreak.com/#companion).

## Using the keyboard

Open [index.html](index.html) in a browser from a local checkout to switch between the Base, Function and Dot layouts, search shortcuts and inspect the receiver designs. The site needs no build step or server.

| Control | Action |
| --- | --- |
| Hold Fn / tap FnSW | Temporarily switch layers / latch the other layer |
| Hold either outer bottom thumb key (Dot) and tap P | Show both battery levels |
| Dot + Z / X | Select USB / Bluetooth |
| Dot + Tab / A / S | Select Bluetooth slot 1 / 2 / 3. Holding for three seconds clears that bond. |
| Tap a key on each sleeping half | Wake both sides and wait for reconnection |
| Hold local Dot + Esc on left or Dot + backslash on right for three seconds | Enter that half’s bootloader with USB connected |

[Release shortcuts and recovery steps](firmware/releases/v1.2/README.md#controls-and-recovery)

## Checking a release

Run `python -B check.py` inside the extracted download, or run this from the repository root.

```sh
python -B firmware/releases/v1.2/check.py
```

The checker verifies both applications without writing to a device. Follow the [backup and restore sequence](firmware/releases/v1.2/README.md#manual-update) before copying files. Both halves use the same drive name.

## Development and hardware

- [Firmware builds and pairing repair](firmware/README.md)
- [Factory key assignments and hardware checklist](docs/stock-hatsu.md)
- [Controller](docs/nRF52840_Microcontroller/doc.md), [lighting](docs/BFWH_AW20216S_LED_Driver/doc.md), [fuel gauge](docs/CW2015_Fuel_Gauge/doc.md), [battery charger](docs/SGM41511_Battery_Charger/doc.md) and [Qi charger](docs/CP2031_Qi_Charger/doc.md)
- [Firmware review](docs/firmware-review.md) and [bootloader and tooling review](docs/tooling-review.md)

The [factory conversion guide](https://www.miaobreak.com/docs/install-guide.html) ([Markdown](docs/install-guide.md)) documents an irreversible procedure for the original factory controller.
