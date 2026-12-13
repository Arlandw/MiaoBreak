"""Direct Hatsu only. The sole device write is an exclusive, validated application UF2."""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import struct
import subprocess
import sys
import time
import warnings

HERE = Path(__file__).resolve().parent
FW = HERE / "firmware" if getattr(sys, "frozen", False) else HERE.parent / "firmware"
sys.path.insert(0, str(FW))
from preflight import PRIOR_DIRECT, export_data, identify, package
from verify import application, check

RECOVERY = FW / "candidates" / "recovery-radio"
ACTIONS = FW / "releases" / "v1.1"
ACTIONS_LABEL = "Direct Enhanced  /  v1.1"
WIRELESS_LABEL = "Wireless  /  v1.2"
BASE = FW / "releases" / "v1.0"
BUILDS = {
    ACTIONS_LABEL: (ACTIONS, "actions-left.uf2", "actions-right.uf2",
        "aba0babafd820dd9b1df3149d4ccf308ed7fdd3091235ef7427523ed9e362e06",
        "906bdd699f833675f4885fc9b39eedc7043f1a5075b9f260cc60b071f1dc8f65"),
    "Recovery  /  v1.1 candidate": (RECOVERY, "radio-left.uf2", "radio-right.uf2",
        "9ada50b647312a28bb4f73702d2b94a4780b713d917278e90055cae7a54fa4cc",
        "906bdd699f833675f4885fc9b39eedc7043f1a5075b9f260cc60b071f1dc8f65"),
    "Baseline  /  v1.0 Enhanced": (BASE, "direct-left-enhanced.uf2", "direct-right.uf2",
        "0b53230d520efe1aedf15f5905bbde1d599a0fa896027e639221604653ed7dc6",
        "3d67bf129fb9fa44459e03fb7613a205cd351337d8238496550e6aba4b3bc5dd")
}
EXPORT_SIZE = 3728 * 512
if sys.platform == "win32":
    BUILDS[WIRELESS_LABEL] = (FW / "releases" / "v1.2", "wireless-left.uf2", "wireless-right.uf2",
        "41c02e1ffafd1286a2cef7f0a20be4832a6a190a3788bc8d7ed73705470af0c0",
        "906bdd699f833675f4885fc9b39eedc7043f1a5075b9f260cc60b071f1dc8f65")


def digest(raw):
    return sha256(raw).hexdigest()


def read_file(path, limit):
    check(not path.is_symlink() and path.is_file() and path.stat().st_size <= limit,
          f"Missing or invalid {path.name}. Check the drive and try again.")
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    check(len(raw) <= limit, f"Oversized {path.name}")
    return raw


def bundled(label):
    folder, left, right, *hashes = BUILDS[label]
    pair = {}
    for side, name, expected in zip(("left", "right"), (left, right), hashes):
        raw = read_file(folder / name, 2**21)
        check(digest(raw) == expected, f"Bundled {side} image failed its integrity check.")
        application(raw, side)
        pair[side] = raw
    return pair


def local_pair(folder):
    """Require a complete verified release from the known Direct catalog."""
    apps = package(folder)
    check(len(apps) == 2, "Choose a Direct pair folder containing two images and SHA256SUMS.")
    pair = {}
    for name, code in apps.items():
        side, _ = known(code)
        raw = read_file(folder / name, 2**21)
        check(application(raw, side) == code and side not in pair, "Pair changed during verification.")
        check(raw == encode_app(code, side), "Unexpected data in the UF2 padding.")
        pair[side] = raw
    left = exact(pair["left"], "left").removesuffix("-left")
    right = exact(pair["right"], "right").removesuffix("-right")
    check(left == right or (left in ("prior-actions","prior-live-actions","prior-wireless") and right=="prior-recovery-radio"),
          "Choose two matching builds from one Direct release.")
    return pair


def known(code):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        side, label = identify(code, {})
    check((side, label) in PRIOR_DIRECT, "Unrecognized build. Automatic updates require a known Direct image.")
    return side, label


def encode_app(code, side):
    """Reframe only the exact catalogued code prefix. Never include the settings tail."""
    count, extra = divmod(len(code), 256)
    check(count > 0 and not extra, "Invalid rollback size")
    blocks = bytearray()
    for i in range(count):
        blocks.extend(struct.pack("<8I", 0x0a324655, 0x9e5d5157, 0x2000, 0x1000 + 256*i,
                                  256, i, count, 0xada52840))
        blocks.extend(code[256*i:256*i+256])
        blocks.extend(bytes(220) + bytes.fromhex("306fb10a"))
    check(application(blocks, side) == code, "Rollback verification failed")
    return bytes(blocks)


def exact(raw, side):
    code = application(raw, side)
    role, label = known(code)
    size, expected = PRIOR_DIRECT[role, label]
    check(role == side and len(code) == size and digest(code) == expected,
          "Unexpected application length or digest")
    return label


@dataclass(frozen=True)
class Drive:
    path: Path
    serial: str
    device: int | None = None


# Match the drive to a physical disk, then to the USB bootloader serial.
# Never select the first removable volume, even if its label matches.
PROBE = r"""
$ErrorActionPreference = 'Stop'
$usb = @(Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'USB\VID_23A4&PID_00B7\*' |
    ForEach-Object { $_.InstanceId.Split('\')[-1] })
$vols = @(Get-Volume | Where-Object FileSystemLabel -eq 'AM_HATSU')
$disk = ''
$letter = ''
if ($usb.Count -eq 1 -and $vols.Count -eq 1 -and $vols[0].DriveLetter) {
    $letter = [string]$vols[0].DriveLetter
    $part = @(Get-Partition -DriveLetter $letter)
    if ($part.Count -eq 1) {
        $n = [int]$part[0].DiskNumber
        $disk = (Get-CimInstance Win32_DiskDrive -Filter "Index=$n").PNPDeviceID
    }
}
@{usb=$usb; count=$vols.Count; disk=$disk; letter=$letter} | ConvertTo-Json -Compress
"""


def match_drive(row):
    check(len(row["usb"]) == row["count"] == 1,
          "Enter bootloader mode on exactly one half, then scan again.")
    serial = row["usb"][0].upper()
    letter = row["letter"].upper()
    disk = (row["disk"] or "").upper()
    check(re.fullmatch("[A-F0-9]{16}", serial) and re.fullmatch("[A-Z]", letter)
          and disk.startswith(r"USBSTOR\DISK&VEN_ADAFRUIT&PROD_NRF_UF2&")
          and serial in disk.split("\\")[-1].split("&"), "Drive and USB identities do not match.")
    return Drive(Path(letter + ":/"), serial)


def detect():
    if sys.platform in ("linux", "darwin"):
        import volumes
        probe = volumes.linux if sys.platform == "linux" else volumes.macos
        try:
            return Drive(*probe())
        except (OSError, subprocess.SubprocessError, KeyError) as exc:
            raise ValueError("Could not map the USB bootloader. Mount AM_HATSU and scan again.") from exc
    check(sys.platform == "win32", "Unsupported USB platform.")
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", PROBE],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=20)
    check(result.returncode == 0, "Windows could not map the bootloader drive. Check its data cable.")
    return match_drive(json.loads(result.stdout))


@dataclass(frozen=True)
class Snapshot:
    drive: Drive
    side: str
    label: str
    info: bytes
    raw: bytes
    rollback: bytes


def inspect(drive):
    info = read_file(drive.path / "INFO_UF2.TXT", 4096)
    check(info.startswith(b"UF2 Bootloader 0.8.0 ") and
          b"Board-ID: nRF52840-AM-Hatsu" in info.splitlines(), "Unsupported loader or board.")
    raw = read_file(drive.path / "CURRENT.UF2", EXPORT_SIZE)
    data = export_data(raw)
    side, label = known(data)
    size, expected = PRIOR_DIRECT[side, label]
    check(digest(data[:size]) == expected, "Installed firmware changed")
    rollback = encode_app(data[:size], side)
    return Snapshot(drive, side, label, info, raw, rollback)


def backup_path(root, snap):
    root = root.resolve()
    check(not root.is_relative_to(snap.drive.path.resolve()) and
          not any((p / "CURRENT.UF2").exists() or (p / "INFO_UF2.TXT").exists()
                  for p in (root, *root.parents)), "Backups must stay off the bootloader.")
    if os.name == "nt":
        import ctypes
        check(ctypes.windll.kernel32.GetDriveTypeW(root.anchor) == 3, "Use local fixed storage for backups.")
    elif snap.drive.device is not None:
        parent = next(p for p in (root, *root.parents) if p.exists())
        check(parent.stat().st_dev != snap.drive.device, "Backups must stay off the bootloader.")
    path = root / f"{snap.side}-{snap.drive.serial}"
    check(path.resolve().parent == root and path.resolve() == path, "Invalid backup directory")
    return path


def save_file(path, raw):
    with path.open("xb") as out:
        check(out.write(raw) == len(raw), "Incomplete backup")
        out.flush()
        os.fsync(out.fileno())
    check(path.read_bytes() == raw, f"Could not verify {path.name}")


def backup(root, snap, target):
    folder = backup_path(root, snap) / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True, mode=0o700)
    record = dict(side=snap.side, serial=snap.drive.serial, installed=snap.label,
                  export=digest(snap.raw), rollback=digest(snap.rollback), target=digest(target))
    for name, raw in [("CURRENT.UF2", snap.raw), ("INFO_UF2.TXT", snap.info),
                      ("rollback.uf2", snap.rollback), ("record.json", json.dumps(record).encode())]:
        save_file(folder / name, raw)
    return folder


def previous(root, snap):
    """Find the last different, verified application for this serial only."""
    directory = backup_path(root, snap)
    for folder in sorted(directory.glob("*"), reverse=True):
        if folder.resolve() != folder or not (folder / "record.json").is_file():
            continue
        rec = json.loads(read_file(folder / "record.json", 4096))
        check(rec["serial"] == snap.drive.serial and rec["side"] == snap.side, "Backup device mismatch")
        raw = read_file(folder / "rollback.uf2", 2**21)
        check(rec["rollback"] == digest(raw) and exact(raw, snap.side) == rec["installed"],
              "Damaged rollback image")
        if raw != snap.rollback:
            return raw, folder.name[:15]
    raise ValueError("No different application backed up for this half yet. The v1.0 baseline is available.")


def verify_last(root, snap):
    """Compare the mounted application to the last completed transfer for this serial."""
    for folder in sorted(backup_path(root, snap).glob("*"), reverse=True):
        if folder.resolve() != folder or not (folder / "record.json").is_file():
            continue
        record = json.loads(read_file(folder / "record.json", 4096))
        check(record["serial"] == snap.drive.serial and record["side"] == snap.side,
              "Transfer history belongs to another controller.")
        check((folder / "sent.sha256").is_file(), "Last attempt has no complete transfer receipt. "
              "Select the intended release and scan to compare it directly.")
        sent = read_file(folder / "sent.sha256", 64).decode("ascii")
        check(sent == record["target"] == digest(snap.rollback),
              "Installed application differs from the last transfer. Review the selected build.")
        return folder.name[:15]
    raise ValueError("No transfers recorded for this half. Select a release to compare it directly.")


def drive_present(path):
    # Windows may reject even a stat of CURRENT.UF2 with WinError 87 during
    # removal. Query the drive-letter mask without touching the retiring volume.
    if os.name == "nt" and path == Path(path.anchor) and path.drive:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        if not mask:
            return None  # Failed query, not evidence of removal.
        return bool(mask & (1 << (ord(path.drive[0].upper()) - ord("A"))))
    return (path / "CURRENT.UF2").exists()


def wait_for_detach(path):
    for _ in range(60):
        try:
            if drive_present(path) is False:
                return True
        except OSError:
            pass  # Retry only the read-only check, never the transfer.
        time.sleep(.25)
    return False


def output_file(drive):
    if drive.device is None:
        return (drive.path / "HATSU.UF2").open("xb", buffering=0)
    # Bind the exclusive create to the reviewed filesystem, even if the
    # desktop unmounts it and reuses the same directory during the transfer.
    directory = os.open(drive.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check(os.fstat(directory).st_dev == drive.device, "Bootloader mount changed. Scan again.")
        fd = os.open("HATSU.UF2", os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        return os.fdopen(fd, "wb", buffering=0)
    finally:
        os.close(directory)


def install(snap, payload, root, probe, progress):
    """One explicit confirmation per transaction. Never retry an uncertain write."""
    exact(payload, snap.side)
    progress("Saving and verifying the private backup…")
    folder = backup(root, snap, payload)
    progress("Checking the serial and installed image again…")
    drive = probe()
    check(drive == snap.drive and inspect(drive) == snap, "Device or firmware changed. Scan again.")
    progress("Writing " + snap.side + " firmware. Keep the USB cable connected.")
    try:
        with output_file(drive) as out:
            if out.write(payload) != len(payload):
                raise IOError("Short USB transfer")
            if drive.device is not None:
                os.fsync(out.fileno())
    except OSError as exc:
        raise IOError("Transfer incomplete or uncertain. Keep USB connected and recheck the drive. "
                      f"Backup saved in {folder}") from exc
    try:
        save_file(folder / "sent.sha256", digest(payload).encode("ascii"))
    except OSError as exc:
        raise IOError("Firmware sent, but the local receipt could not be saved. "
                      "Check the installed image before retrying.") from exc
    progress("Transfer sent. Waiting for the bootloader to disconnect…")
    return folder, wait_for_detach(drive.path)


def reconnect(snap):
    """Positive liveness evidence only. A new bootloader read is needed to attest code."""
    import device
    for _ in range(15):
        time.sleep(1)
        try:
            if snap.side == "left":
                if any(d.get("product_string") == "Hatsu Left" and
                       (d.get("serial_number") or "").upper() == snap.drive.serial
                       for d in device.hid.enumerate(device.VID, device.PID)):
                    return True
            else:
                path = device.discover()[2]
                if path and device.exchange(path)["split"]:
                    return True
        except (OSError, ValueError, RuntimeError):
            continue
    return False
