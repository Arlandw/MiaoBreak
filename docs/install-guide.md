# Angry Miao Hatsu → ZMK: Complete Step-by-Step Conversion & Flashing Guide

> [!CAUTION]
> **Read this first before touching a screwdriver:**
> 1. **One-way conversion:** This procedure erases the factory Angry Miao firmware permanently. Stock Angry Miao firmware cannot be restored afterward.
> 2. **Already running ZMK?** **STOP! Do NOT open your keyboard and do NOT run `flash.bat` / `flash.sh`.** Jump straight to [Part 7: Future USB-Only Updates](#part-7-future-usb-only-updates-never-open-the-case-again).
> 3. **Why opening is required once:** Stock Hatsu firmware uses a cryptographically signed bootloader (ECDSA-P256) that blocks unsigned USB flashes. You only have to open the keyboard **once** to install the open UF2 bootloader (`AM_HATSU`). After that, all future firmware updates happen over USB-C.

---

## What You Need (Shopping List)

| Item | Notes | Buy on Amazon |
| --- | --- | --- |
| **ST-Link V2 USB programmer** | Official [Adafruit ST-Link V2](https://www.adafruit.com/product/2548) or inexpensive aluminum USB clone (~$5–$10). | [Aideepen ST-Link V2 Clone](https://www.amazon.com/dp/B01J7N3RE6?tag=arland04-20) |
| **3× Female-to-Female DuPont jumper wires** | Usually included with ST-Link V2 clones; grab a spare pack if yours didn't include them. | [Female-to-Female DuPont Wires](https://www.amazon.com/s?k=female+to+female+dupont+jumper+wires+20cm&tag=arland04-20) |
| **1× 3-pin male header strip** (2.54 mm pitch) | Snap 3 pins off any standard breakaway strip — lets you flash with **zero soldering**. | [2.54mm Breakaway Male Pin Headers](https://www.amazon.com/s?k=2.54mm+male+pin+header+strip+breakaway&tag=arland04-20) |
| **Small Phillips screwdriver (`PH0` / `PH00`) + plastic pry tool** | For gently peeling the rubber feet and removing the 5 screws on each half. | [iFixit Pro Tech Toolkit](https://www.amazon.com/dp/B01GF0KV6G?tag=arland04-20) · [Budget Precision Driver + Pry Kit](https://www.amazon.com/s?k=precision+screwdriver+set+PH0+PH00+plastic+spudger+pry+tool&tag=arland04-20) |
| **1–2 USB-C DATA cables** | **Must transfer data, not charge-only!** Test with a phone or USB drive first if unsure. | [Anker USB-C Data Cable 2-Pack](https://www.amazon.com/s?k=Anker+USB+C+data+cable+2+pack&tag=arland04-20) |
| **Computer (Windows, macOS, or Linux)** | With OpenOCD installed (Part 1 below). | — |

*Disclosure: As an Amazon Associate, this page earns from qualifying purchases.*

---

## Have Your AI Agent Do It For You

Using **Claude Code, Codex, Antigravity, Cursor, or Gemini CLI**? Copy one of the prompts below into your AI coding agent inside the `MiaoBreak` folder. Your agent will install/verify tools, check every firmware hash, detect USB drives, back up your board privately, and pause at every physical step so you never flash the wrong half or wire the wrong pin.

> [!NOTE]
> An AI agent can run every terminal command, file verification, backup, and USB copy automatically — **your hands still do the physical steps** (unplugging both batteries, tilting the 3-pin SWD header, and plugging USB-C cables when the agent asks).

### Prompt A — First-Time Stock Hatsu → ZMK Conversion
```text
Help me convert my stock Angry Miao Hatsu to ZMK step by step using the MiaoBreak repo in this folder.

Strict safety rules:
1. First ask me to confirm my Hatsu is still on STOCK Angry Miao firmware (if it already runs ZMK, STOP and do not run flash.bat/flash.sh or nrf52_recover).
2. Check/install OpenOCD (`openocd --version`), verify the ST-Link V2 driver, and verify the exact Right and Left ZMK .uf2 files BEFORE telling me to open the keyboard (NEVER flash a raw CURRENT.UF2 backup).
3. Walk me through ONE physical step at a time and wait for my confirmation before running any command:
   - Unplug BOTH internal white 2-pin batteries (keep both unplugged until BOTH halves have ZMK flashed).
   - Verify ONLY 3 wires are connected on my ST-Link V2: SWCLK, SWDIO, GND — NO 3.3V or 5.0V.
   - Verify the SQUARE hole on the Hatsu 4-hole SWD port stays EMPTY (counting away from square: Pin 1 = SWDCLK, Pin 2 = SWDIO, Pin 3 = GND).
   - Flash bootloader via SWD inside `flashing/` (RIGHT half first, then LEFT half), only running OpenOCD after I confirm USB-C is plugged into that half and I am holding gentle tilt pressure on the 3-pin header.
   - Confirm `AM_HATSU` mounts after power-cycling USB-C on each half, then tell me to unplug the ST-Link completely.
4. For the ZMK .uf2 flash (both batteries STILL unplugged, ONLY ONE half plugged into USB at a time):
   - Detect when exactly ONE `AM_HATSU` drive mounts (abort if >1).
   - Flash RIGHT half FIRST with the verified Right .uf2, wait for auto-eject, then have me unplug Right USB.
   - Flash LEFT half SECOND with the verified Left .uf2, wait for auto-eject, and have me leave Left USB plugged in.
5. Guide me to reconnect RIGHT battery first, then LEFT battery second, and verify typing (`A` and `J`) plus `Dot + P` battery lights before I screw the cases closed.
```

### Prompt B — Everyday USB-Only Update (Already Running ZMK)
```text
Help me safely update my already-ZMK-converted Angry Miao Hatsu over USB without opening the case.

Strict safety rules:
1. NEVER run flash.bat, flash.sh, OpenOCD, or nrf52_recover, and NEVER flash a bootloader update UF2 or a raw CURRENT.UF2 backup.
2. Verify the target Right and Left .uf2 files offline first (SHA-256, < 0xD4000 settings boundary, embedded side strings).
3. Update RIGHT FIRST (`Dot + I` while linked), then LEFT SECOND (`Dot + E`), ONE half at a time:
   - Verify exactly ONE `AM_HATSU` drive is mounted.
   - Copy `CURRENT.UF2` and `INFO_UF2.TXT` to a private local backup folder outside this git repo (never share or commit it).
   - Verify the fresh `CURRENT.UF2` matches the expected physical side before writing.
   - Copy ONLY the matching single .uf2 file, wait for auto-unmount, and confirm `J` (after Right) and `A` + `J` + `Dot + P` + Bluetooth (after Left) before finishing.
```

---

## Part 1: Prepare Software & Firmware BEFORE Opening the Keyboard

### 1.1 Install OpenOCD
* **Windows:** Install via Chocolatey (`choco install openocd` in an Administrator terminal) or download the [GNU Toolchains OpenOCD installer](https://gnutoolchains.com/arm-eabi/openocd/).
  * *Windows ST-Link driver note:* Plug in your ST-Link V2 by itself and check **Device Manager → Universal Serial Bus devices**. If it shows a yellow warning triangle, install the official ST-Link USB driver (STSW-LINK009) or use Zadig to bind `STM32 STLink` to `WinUSB`.
* **macOS:** `brew install openocd`
* **Ubuntu / Debian Linux:** `sudo apt update && sudo apt install openocd`

Confirm OpenOCD works by opening a terminal and running:
```sh
openocd --version
```

### 1.2 Locate the Exact Firmware Files You Will Flash
You need **two** ZMK `.uf2` files (one for Right, one for Left):
* **Standard v1.2 release:**
  * Right half: `firmware/releases/v1.2/wireless-right.uf2`
  * Left half: `firmware/releases/v1.2/wireless-left.uf2`
  * Verify them before starting (read-only check):
    ```sh
    python -B firmware/releases/v1.2/check.py
    ```
* **Or your custom/updated pair** (for example `radio-right.uf2` and `radio-left.uf2`): make sure you know which file is **Right** and which file is **Left**.

> [!WARNING]
> **NEVER** flash a raw `CURRENT.UF2` backup file (copied from the `AM_HATSU` drive) onto a keyboard — always flash a clean release `.uf2` application image instead.

---

## Part 2: Open Both Halves & Unplug Both Batteries

![Inside the Angry Miao Hatsu — Left and Right PCB Anatomy](guide-images/inside-anatomy.png)

Do this gently on a clean desk mat for **both** the Left and Right halves:

1. **Unplug all USB cables** and make sure the halves are off any Qi wireless charging pad.
2. **Peel off the rubber feet on the bottom plate.**
   * Slide a fingernail or plastic guitar pick underneath slowly so you don't tear the rubber or strip the adhesive.
   * Stick the feet adhesive-side down on wax paper or a clean lid so they stay reusable.
3. **Remove the 5 small screws** around the outer rim of the bottom plate. Keep them in a small tray.
4. **Lift the bottom plate VERY SLOWLY (like opening a book).**
   * **The 5,000 mAh battery is glued to the inside of the bottom plate** and connected to the black circuit board by a short red/black wire. Do **not** yank the lid off!
5. **Unplug the white 2-pin battery connector** (labeled **`1. BATTERY PLUG`** in the image above):
   * Pinch the **white plastic plug itself** (never pull by the thin wires) and wiggle it straight out of the white socket on the PCB.
   * Set the bottom plate + battery safely aside.
6. **Do NOT touch the flat black ribbon cable** (labeled **`4. RIBBON CABLE`**).
   * *(The tiny 2-pin brass spring block near the top corner is just for the wireless Qi coil on the bottom plate—you can ignore it; it reconnects automatically when you close the case.)*

> [!IMPORTANT]
> **Keep BOTH batteries completely unplugged** until Part 6. Leaving a battery connected during flashing can cause the halves to power up and pair early in the wrong state.

---

## Part 3: Wire the ST-Link V2 (No Soldering Needed)

![SWD Wiring Cheat Sheet](guide-images/wiring-cheatsheet.png)

### 3.1 Connect ONLY 3 Wires to the ST-Link V2
Read the pin diagram printed directly on the metal body of **your** ST-Link V2 (cheap clones vary in pin order!). Plug 3 female jumper wires onto:
* **`SWCLK`**
* **`SWDIO`**
* **`GND`**

> [!CAUTION]
> **DO NOT connect `3.3V`, `5.0V`, `RST`, or `SWIM`!** The keyboard will get clean, regulated power from its own USB-C cable instead.

![ST-Link V2 with 3 wires connected](../img/st_link.png)

### 3.2 Build the Solderless 3-Pin Probe
Push the other ends of those 3 female jumper wires side-by-side onto a **3-pin male header strip** in this exact order:

```text
Pin #1: SWCLK   |   Pin #2: SWDIO   |   Pin #3: GND
```

![3 female DuPont wires and 3-pin male header](../img/dupont_headers.png)

### 3.3 Memorize the "Square Hole" Rule
Every Hatsu PCB has a 4-hole debug port: **1 SQUARE hole** + **3 ROUND holes**.

![Close-up of the 4-hole SWD debug port](../img/pinout.png)

* **SQUARE hole (`VDD`):** **ALWAYS LEAVE THIS HOLE EMPTY!**
* **Round hole #1 (closest to square):** **`SWDCLK`**
* **Round hole #2 (middle):** **`SWDIO`**
* **Round hole #3 (farthest from square):** **`GND`**

Double-check the orientation on each half:
* **RIGHT half:** Port is horizontal along the top edge. Square hole is on the **LEFT** → your 3 pins go into the 3 round holes to the **right** of it (`SWDCLK`, `SWDIO`, `GND`).
* **LEFT half:** Port is angled in the middle of the PCB. Square hole is at the **TOP-RIGHT** → your 3 pins go into the 3 round holes going **down-left** (`SWDCLK`, `SWDIO`, `GND`).

---

## Part 4: Flash the UF2 Bootloader (SWD — One Half at a Time)

Do the **RIGHT half first**, then repeat the exact same steps for the **LEFT half**.

### 4.1 Flash the RIGHT Half Bootloader
1. **Plug the ST-Link V2** into a USB-A port on your computer.
2. **Plug a USB-C DATA cable** from your computer into the **RIGHT half's USB-C port** (battery must still be unplugged!). This powers the board safely.
3. Open a terminal and **change into the `flashing` folder first** (important—the script expects to be run from inside `flashing/`):
   ```sh
   cd path/to/MiaoBreak/flashing
   ```
4. Insert your 3-pin male header into the **3 ROUND holes** on the Right PCB (leaving the **square hole on the left empty**):

   ![Right half with 3-pin header inserted](../img/right_side_plugged.png)

5. **The Tilt Trick:** Gently tilt the 3-pin header slightly to one side so all 3 metal pins press firmly against the gold walls of the through-holes. Keep steady pressure! *(Having a second person press Enter on the keyboard makes this effortless.)*
6. Run the bootloader flasher:
   * **Windows:**
     ```bat
     flash.bat
     ```
   * **macOS / Linux:**
     ```sh
     sh flash.sh
     ```
7. Hold the pins steady for ~5 seconds until you see:
   ```text
   ****FLASHING BOOTLOADER****
   ****PLEASE POWER CYCLE YOUR BOARD****
   ```
8. **Remove the 3-pin header** from the board.
9. **Unplug and replug the USB-C cable** on the Right half.
10. **Verify:** A new USB flash drive named **`AM_HATSU`** MUST appear in File Explorer / Finder!
    * If `AM_HATSU` appears: **SUCCESS!** Leave it or unplug Right's USB-C for a moment while you do Left.
    * If it does not appear, see [Troubleshooting](#part-8-troubleshooting).

### 4.2 Flash the LEFT Half Bootloader
1. Unplug the Right half's USB-C cable so **only one half is connected at a time**.
2. Plug the USB-C DATA cable into the **LEFT half** (battery still unplugged!).
3. Insert your 3-pin male header into the **3 ROUND holes** on the Left PCB (leaving the **square hole at the top-right empty**):

   ![Left half with 3-pin header inserted](../img/left_side_plugged.png)

4. Hold gentle sideways tilt pressure and run `flash.bat` (Windows) or `sh flash.sh` (macOS/Linux).
5. Wait for `****PLEASE POWER CYCLE YOUR BOARD****`, remove the 3-pin header, unplug and replug Left's USB-C cable, and verify **`AM_HATSU`** appears.
6. **Unplug the ST-Link V2 from your computer and put it away—you are 100% done with SWD forever!**

---

## Part 5: Flash Your ZMK Firmware Over USB (Strict Order!)

![Exact Flashing and Reassembly Order](guide-images/flash-sequence.png)

> [!WARNING]
> **Both halves show the exact same USB drive name: `AM_HATSU`.**
> Plug in **ONLY ONE HALF AT A TIME** so it is physically impossible to flash the wrong side!

### 5.1 Flash RIGHT Half FIRST (Batteries Still Unplugged)
1. Make sure **LEFT is unplugged** from USB and **both batteries are unplugged**.
2. Plug your USB-C DATA cable into the **RIGHT half**.
3. Wait for the **`AM_HATSU`** drive to appear.
4. Drag-and-drop (copy) **ONLY** your **Right** firmware file onto `AM_HATSU`:
   * `wireless-right.uf2` *(or your custom `radio-right.uf2`)*
5. **Do not touch the cable** while copying. In 2–5 seconds, the `AM_HATSU` drive will automatically eject/disappear—that means flashing finished!
   * *(Normal behavior: After flashing, the Right half will NOT show up as a USB device in Windows/macOS anymore. It talks wirelessly to the Left half.)*
6. **Unplug the USB-C cable from the Right half.**

### 5.2 Flash LEFT Half SECOND (Batteries Still Unplugged)
1. Plug your USB-C DATA cable into the **LEFT half**.
2. Wait for the **`AM_HATSU`** drive to appear.
3. Drag-and-drop (copy) **ONLY** your **Left** firmware file onto `AM_HATSU`:
   * `wireless-left.uf2` *(or your custom `radio-left.uf2`)*
4. Wait 2–5 seconds for `AM_HATSU` to automatically disappear.
5. **LEAVE the Left USB-C cable plugged in!** Your computer should now detect a normal USB keyboard (**Hatsu Left**).

---

## Part 6: Reconnect Batteries, Pair, Test & Close the Case

Follow this exact order so both halves pair cleanly on the first boot:

1. **Reconnect the RIGHT battery FIRST:**
   * Line up the white 2-pin battery plug (red/black wire orientation matches the keyed slot—never force it!) and press it firmly into the Right PCB's white socket.
2. **Reconnect the LEFT battery SECOND** (while Left is still plugged into USB-C).
3. **Wait 5–10 seconds** for the Right half to connect wirelessly to the Left half.
4. **Test BEFORE closing the screws:**
   * Open Notepad / TextEdit on your PC.
   * Tap **`A`** (Left half) and **`J`** (Right half) — both should type immediately!
   * Hold either outer bottom thumb key (**Dot ●**) and tap **`P`** — both side light bars should display their battery color (red <25%, amber 25–49%, yellow-green 50–74%, green ≥75%).
5. **Close both halves carefully:**
   * Gently tuck the red/black battery wire into the empty recessed pocket so it cannot be pinched by a screw or the case rim.
   * Lower the bottom plate straight onto the case (the 2 brass Qi spring pins make contact automatically).
   * Reinstall the **5 screws** per half—snug, not overtightened.
   * Press the **rubber feet** back into their recesses.

**Congratulations — your Angry Miao Hatsu is now running ZMK!**

---

## Part 7: Future USB-Only Updates (Never Open the Case Again)

Now that both halves have the `AM_HATSU` UF2 bootloader installed, **never run `flash.bat` / `flash.sh` again** and never open the case for firmware updates.

[Get v1.2 and Companion](https://github.com/Arlandw/MiaoBreak/releases/tag/v1.2). In Companion choose **Recovery > Update firmware**. Once installed, use **Edit keymap > Advanced actions** to save macros, combos, tap dance and hold-tap timing without a restart.

### Everyday Shortcuts (Hold either outer bottom thumb key **Dot ●** + key)
| Shortcut | Action |
| --- | --- |
| **Dot + I** | Enter **Right** half USB bootloader (`AM_HATSU`) when split is linked |
| **Dot + E** | Enter **Left** half USB bootloader (`AM_HATSU`) |
| **Dot + W / O** | Restart Left / Right half |
| **Dot + U** | Unlock ZMK Studio / Companion over USB |
| **Dot + P** | Show battery level on both light bars |
| **Dot + Z / X** | Switch output to USB / Bluetooth |
| **Dot + Tab / A / S** | Select Bluetooth slot 1 / 2 / 3 (hold 3 s to clear that slot's bond) |
| **Local Dot + `\` or `Esc` (hold 3 s on USB)** | Independent bootloader entry *(on recovery firmware builds — works even if split is disconnected)* |
| **Local Dot + `O` or `W` (hold 3 s)** | Independent half restart *(on recovery firmware builds)* |

### Safe Future Update Checklist
1. Connect **both** halves to your PC with USB-C data cables.
2. From v1.1 or v1.1 RC1, update only the left using **Wireless / v1.2** over USB. Disconnect USB after the upgrade and use Dot + X then Dot + U on a paired Windows PC. For a full pair, **update RIGHT first (`Dot + I`), then LEFT second (`Dot + E`)** — one `AM_HATSU` drive at a time!
3. Before copying a new `.uf2`, copy `CURRENT.UF2` + `INFO_UF2.TXT` to a **private backup folder** on your PC (never share or flash `CURRENT.UF2`, as it contains Bluetooth keys).
4. Once `AM_HATSU` mounts, **always finish copying a valid same-side `.uf2`** rather than just unplugging USB (unplugging after mounting leaves the bootloader waiting indefinitely).
5. Normal `.uf2` app updates automatically preserve your Bluetooth pairings, ZMK Studio remaps, lighting preferences, and bootloader.

---

## Part 8: Troubleshooting

| Problem | Cause & Fix |
| --- | --- |
| **`Error: open failed`** in OpenOCD | ST-Link isn't recognized by Windows. Unplug/replug ST-Link, install the ST-Link USB driver (STSW-LINK009) or use Zadig → `WinUSB` for `STM32 STLink`. |
| **`Error: Target not examined`** or **`SWD DPIDR`** error | One of three things: **(1)** USB-C cable isn't plugged into the Hatsu half to power it, **(2)** the 3-pin header isn't tilted firmly enough against the gold holes, or **(3)** `SWCLK` and `GND` are flipped (check the **square hole = empty** rule!). |
| **OpenOCD succeeded, but `AM_HATSU` drive never shows up** | You are using a **charge-only USB-C cable** or a flaky USB hub. Try a known-good USB-C data cable plugged directly into the PC, and unplug/replug it once after flashing. |
| **Left half types, Right half doesn't** | Make sure Right's battery is firmly seated, tap `J` on the Right half to wake it, and wait 5 seconds. If you flashed Left first or kept batteries connected during flashing, unplug both batteries, plug Left USB-C in, plug Right battery in first, then Left battery. |
| **Right half identifies as Hatsu Left** | Stop and verify the physical side and its private backup before writing again. The installed application identity may be wrong. Do not use automatic updates until the mismatch is resolved. |
| **Accidentally dropped the wrong file / folder onto `AM_HATSU`** | Never drag a whole folder or `CURRENT.UF2` onto `AM_HATSU`. Re-enter bootloader for that half and copy **only** the single verified `.uf2` file for that side. |
