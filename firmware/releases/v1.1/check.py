"""Read-only integrity and side check for the Hatsu Direct Enhanced v1.1 pair."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools" if (ROOT / "tools").is_dir() else ROOT.parents[1]))
from preflight import export_data, identify
from verify import application, check

PAIR = {
    "left": ("actions-left.uf2", "aba0babafd820dd9b1df3149d4ccf308ed7fdd3091235ef7427523ed9e362e06"),
    "right": ("actions-right.uf2", "906bdd699f833675f4885fc9b39eedc7043f1a5075b9f260cc60b071f1dc8f65"),
}


def verify_pair(folder):
    apps = {}
    for side, (name, digest) in PAIR.items():
        raw = (folder / name).read_bytes()
        check(sha256(raw).hexdigest() == digest, f"Incorrect v1.1 file: {name}")
        apps[name] = application(raw, side)
    return apps


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("export", nargs="?", type=Path, help="Private CURRENT.UF2 copy")
    parser.add_argument("--folder", type=Path, default=ROOT, help="Directory containing both UF2s")
    args = parser.parse_args()
    apps = verify_pair(args.folder)
    print("Hatsu v1.1 Direct Enhanced | Both firmware files verified.")
    if args.export:
        data = export_data(args.export.read_bytes())
        side, installed = identify(data, apps)
        name = PAIR[side][0]
        print(f"Recognized {side} half | {installed}")
        if installed == name:
            print("Already matches v1.1. No write needed.")
        elif installed in ("working", "unlisted-build"):
            raise ValueError("Unrecognized or legacy firmware. Stop and review migration separately.")
        else:
            print(f"Matching v1.1 application for this export: {name}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
