"""Verify the XIAO receiver kit and optionally a private Hatsu export, read only."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools" if (ROOT / "tools").is_dir() else ROOT.parents[1]))
from preflight import export_data
from verify import application, check

IMAGES = {
    "left": ("satellite", "e592c6d63127fb833733923ca4f1df68ef45070eee1880417f534a134d57085e"),
    "right": ("satellite-right", "53f00afaa177d7fc4f9e2c97be1484fd2d044799ba1f0a7968cbbebe2fec1556"),
    "xiao": ("receiver", "e505c20038522e152a7f5f705f9e37c468854f99921bbfb1c716a2bb96fa8ef3"),
}
DIRECT = {
    "left": (286976, "14c882fe7e2cdf5a354369b69ba7f5c2c36953bdc219d2f73a91b476cffdb1ec"),
    "right": (195072, "98b987b0daefb0b32076f00d20bd2c5b1c0a4899abf5b3f9db1569f285fd212d"),
}


def verify_kit(folder):
    images = {}
    for target, (role, digest) in IMAGES.items():
        path = folder / f"dongle-{target}.uf2"
        raw = path.read_bytes()
        check(sha256(raw).hexdigest() == digest, f"Incorrect release file: {path.name}")
        images[target] = application(raw, role)
    return images


def inspect_half(raw, side, images):
    data = export_data(raw)
    if data.startswith(images[side]):
        return f"{side} already matches Receiver v1.0. Skip this half."
    length, digest = DIRECT[side]
    check(sha256(data[:length]).hexdigest() == digest,
          f"Expected the {side} Direct v1.2 or Receiver v1.0 application. Stop and verify the side and release.")
    offset = 0xe3000 - 0x1000
    check(data[offset:offset + 0x7000] == b"\xff" * 0x7000,
          "Receiver settings already occupied. Stop and review existing pairings before switching.")
    return f"Direct v1.2 {side} verified. First receiver install: dongle-{side}.uf2"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", choices=DIRECT)
    parser.add_argument("export", nargs="?", type=Path)
    args = parser.parse_args()
    if bool(args.export) != bool(args.side):
        parser.error("Supply both --side and the path to the private CURRENT.UF2 copy.")
    images = verify_kit(ROOT)
    print("Receiver v1.0 | All three files verified.")
    if args.export:
        print(inspect_half(args.export.read_bytes(), args.side, images))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
