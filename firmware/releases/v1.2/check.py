"""Read-only integrity and side check for the Hatsu Direct Wireless v1.2 pair."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools" if (ROOT / "tools").is_dir() else ROOT.parents[1]))
from preflight import export_data, identify
from verify import application, check

PAIR = {
    "left": ("wireless-left.uf2", "41c02e1ffafd1286a2cef7f0a20be4832a6a190a3788bc8d7ed73705470af0c0"),
    "right": ("wireless-right.uf2", "906bdd699f833675f4885fc9b39eedc7043f1a5075b9f260cc60b071f1dc8f65"),
}


def verify_pair(folder):
    apps = {}
    for side, (name, digest) in PAIR.items():
        raw = (folder / name).read_bytes()
        check(sha256(raw).hexdigest() == digest, f"Incorrect v1.2 file: {name}")
        apps[name] = application(raw, side)
    return apps


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("export", nargs="?", type=Path, help="Private CURRENT.UF2 copy")
    parser.add_argument("--folder", type=Path, default=ROOT, help="Directory containing both UF2s")
    args = parser.parse_args()
    apps = verify_pair(args.folder)
    print("Hatsu v1.2 Direct Wireless | Both firmware files verified.")
    if args.export:
        data = export_data(args.export.read_bytes())
        side, installed = identify(data, apps)
        name = PAIR[side][0]
        print(f"Recognized {side} half | {installed}")
        if installed == name:
            print("Already matches v1.2. No write needed.")
        elif installed in ("working", "unlisted-build"):
            raise ValueError("Unrecognized or legacy firmware. Stop and review migration separately.")
        else:
            print(f"Matching v1.2 application for this export: {name}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
