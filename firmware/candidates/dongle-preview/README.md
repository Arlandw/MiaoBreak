# XIAO receiver preview

Offline build only. The receiver has not been tested with a physical XIAO. Leave the working Direct pair installed until the receiver passes USB checks.

| Image | Target | Role |
| --- | --- | --- |
| dongle-xiao.uf2 | Seeed Studio XIAO nRF52840 with matching ZMK flash layout | USB keyboard, Studio, Companion, layout and settings |
| dongle-left.uf2 | Hatsu left only | Wireless satellite |
| dongle-right.uf2 | Hatsu right only | Wireless satellite |

Run `bash /path/to/firmware/build-dongle.sh` in the pinned west workspace. Run `python3 /path/to/firmware/verify_dongle.py --check-only` there to recheck the build trees. The verifier checks the three board targets, application boundaries, matrix, split roles, USB interfaces, settings banks and satellite recovery hooks. Run `sha256sum -c SHA256SUMS` in this folder for the staged images.

## Hardware acceptance

1. With the Hatsu still on Direct, identify the XIAO bootloader and verify support for the application at 0x27000 with settings beginning at 0xec000. A USB drive name alone cannot establish that layout. Never send a receiver image to a Hatsu.
2. After approval, test the receiver alone. Check for Hatsu Receiver, USB HID, the Studio serial port and locked Companion controls with neither satellite linked. Disconnect Direct left USB when using the preview app to avoid two active controllers.
3. Before changing either half, verify the local Direct rollback images and preserve private backups. The Direct updater cannot install or roll back satellites. The satellite builds use a separate settings bank. Check each local USB recovery shortcut independently.
4. Test both pairing orders, all keys, Studio unlock, lighting, timer persistence, independent sleep and wake, and receiver unplug and replug. Companion labels batteries by pairing slot. Both links must be up to apply changes. Detailed voltage history remains Direct-only.

The preview Windows package is portable. Extract it separately and run Hatsu.exe. Keep the installed 0.3.2 app for Direct. The receiver must stay powered while using the satellites.
