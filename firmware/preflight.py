"""Read-only comparison of a Hatsu CURRENT.UF2 export and a candidate set.

Unlisted builds have tentative identity only. Never print or copy the settings
payload. A matching checksum is an integrity check, not authentication.
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import struct
import re
import warnings

from verify import application, check, images, image_role, PROFILES

# Hash just the application regions of the working legacy pair, never NVS.
WORKING = {
    "left": (248320, "729184dd1a7ca7f74c9fbc8c68c03345ba972841894f9b2685631d34da50c5f1"),
    "right": (162560, "0a18c676fa5c78434b8253e293cab1df0a02ecd172c7f66bfe46aa66aac85180"),
}


# Previous Direct releases. Match code only, never settings.
PRIOR_DIRECT = {
    ("left", "prior-wireless-left"): (286976, "14c882fe7e2cdf5a354369b69ba7f5c2c36953bdc219d2f73a91b476cffdb1ec"),
    ("left", "prior-live-actions-left"): (284928, "3ccfb4c248dd92dbd14a35db7915e873d1ef925bd74ea20b9471d63962d6f8c4"),
    ("left", "prior-actions-left"): (284672, "309781fda7595552bcde7b20cf107d0e6f5da011b5597ee6736c9aeff1870695"),
    ("left", "prior-recovery-radio-left"): (278016, "ca1f26b94b6e44ea84aeef78bec611a4eeee72b3d76dd93ef68a0ef24dc6bcf0"),
    ("right", "prior-recovery-radio-right"): (195072, "98b987b0daefb0b32076f00d20bd2c5b1c0a4899abf5b3f9db1569f285fd212d"),
    ("left", "prior-radio-left"): (275456, "0178026db2de7cc51445aeabbbf16961f14b0457baa5ed0afbeeb42f75ed409d"),
    ("right", "prior-radio-right"): (192512, "13cf295393109eb33da462aa7f3e89107e21a6c61281928f5bd6663639900f53"),
    ("left", "prior-gauge-wake-left"): (275456, "d439a98541f2425ccc835da19d165d9eb40ff68a45fcd25e07bf0091681fd836"),
    ("right", "prior-gauge-wake-right"): (192256, "22b219e8082ff2d869cce765e3817f03120ebb4eee1c3b5d9bb8117afc4de2c3"),
    ("left", "prior-diagnostics-0.2-left"): (275200, "f45f5429acc39d8cb962b0cbfbd6be78ed3e297208e58876d783256cb753b322"),
    ("right", "prior-diagnostics-0.2-right"): (192000, "8a508559ae932a49ee6f8568d5b060563f539a84687103c3f3343d43a15fa014"),
    ("left", "prior-companion-0.1-left"): (274176, "6da629cbff97f09aefb72ee4154be418fd8819cf3847a431287c524933cbe916"),
    ("right", "prior-companion-0.1-right"): (191488, "5b3bc6385c0f682c0e71554f59e6cac2d091a5349d3207b5b984f2ecc682096a"),
    ("left", "prior-v1.0-enhanced"): (273152, "353122358bbf02585c5cfa51c553d15f1d55b076f8726b5911fa0f8e406d8e66"),
    ("right", "prior-v1.0-right"): (191232, "2d4abd989246eaccf9a19b79ad051a655271a430edd329eb5aae5f0490fe16e9"),
    ("right", "prior-power-right"): (201984, "fedf5bf680b8586b1555a8fa5d976c6c5f9f9a9e9c6854eefae4f1dbfe87492b"),
    ("left", "prior-engine-enhanced"): (271872, "8ea312cba9a305918acbcbf8e74af8db7fdf4b8d5b3ea449568ea075c34d1ee9"),
    ("right", "prior-engine-right"): (199680, "c0803b98d8107719425d3e17b9dc370ce5c41072c125a2460ad41f8633f14e74"),
    ("left", "prior-wave-enhanced"): (269568, "bfc1e6203ee7f2f84bd92654cb8f00d2954ac03939acc0b25115f3a69bce96fa"),
    ("right", "prior-wave-right"): (198400, "394fc547d4b4e0ef4512ab81779bf7cb5d6572beee0cd0939d3bf07deec993fa"),
    ("left", "prior-direct-stock"): (267776, "93433fbf00533f341b5a9938575818bababc3ed546c820d8f840c41060efa29c"),
    ("right", "prior-direct-stock"): (198144, "0ce5f4c911b130a7b16bc9c23da4641e69e81517b85d98a3514d8a65b3c77b98"),
    ("left", "prior-usb-bright-stock"): (268032, "5b4cc4ed2512b7750d4526526aa4a0b7fb331180bac7fa04f8c41552fe15c87b"),
    ("left", "prior-usb-bright-enhanced"): (269312, "4fd924fedbc61764ccdbc729ad11084ccb6adcde7e9be6ac15b501a9b0661799"),
    ("right", "prior-usb-bright-right"): (198400, "bbd80d6c3cb19403d33cda9b2d0e9db133e638cce93f3164dd561b374adb46ef"),
}


def export_data(raw):
    check(len(raw) == 3728 * 512, "Expected an AM_HATSU bootloader export")
    data = bytearray()
    for number in range(3728):
        b = raw[number * 512:(number + 1) * 512]
        header = (0x0a324655, 0x9e5d5157, 0x2000, 0x1000 + number * 256,
                  256, number, 3728, 0x23a400b7)
        check(struct.unpack_from("<8I", b) == header and b[-4:] == bytes.fromhex("306fb10a"),
              "Incorrect bootloader family, block address or framing")
        data.extend(b[32:288])
    return data


def package(path):
    expected = {name: role for role, _, _, name in images()}
    checksums = {}
    for line in (path / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        check(name not in checksums, "Duplicate candidate")
        checksums[name] = digest
    if len(checksums) == 2:
        match = re.fullmatch(r"([a-z0-9]+(?:-[a-z0-9]+)*)-(left|right)\.uf2", next(iter(checksums)))
        check(match and match[1] not in ("direct", "dongle"), "Malformed pair name")
        expected = {f"{match[1]}-{side}.uf2": side for side in ("left", "right")}
    check(checksums.keys() == expected.keys(), "Incomplete set")
    result = {}
    for name, role in expected.items():
        check(not (path / name).is_symlink(), "Symlinked candidate")
        raw = (path / name).read_bytes()
        check(sha256(raw).hexdigest() == checksums[name], f"Damaged candidate: {name}")
        result[name] = application(raw, role)
    return result


def identify(data, candidates):
    matches = []
    for side, (length, digest) in WORKING.items():
        if sha256(data[:length]).hexdigest() == digest:
            matches.append((side, "working"))
    for name, app in candidates.items():
        if data.startswith(app):
            role = image_role(app)
            if role != "receiver":
                side = "left" if role in ("left", "satellite") else "right"
                matches.append((side, name))
    if not matches:
        for identity, (length, digest) in PRIOR_DIRECT.items():
            if sha256(data[:length]).hexdigest() == digest:
                matches.append(identity)
    if not matches:
        code = data[:0xd4000 - 0x1000]
        check(len(code) >= 64, "Truncated application")
        stack, reset, nmi, fault = struct.unpack_from("<4I", code)
        check(0x20000000 < stack <= 0x20040000 and stack % 8 == 0, "Invalid stack pointer")
        for vector in (reset, nmi, fault):
            check(vector & 1 and 0x1040 < vector < 0x1000 + len(code), "Invalid application vector")
            offset = (vector & ~1) - 0x1000
            check(code[offset:offset + 2] not in (b"\xff\xff", b"\0\0"), "Empty vector target")
        side = image_role(code)
        check(side in ("left", "right"), "Unlisted satellite or receiver")
        warnings.warn("Unlisted build: tentative side from application markers only. "
                      "Verify physical half and settings compatibility independently.", stacklevel=2)
        return side, "unlisted-build"
    check(len(matches) == 1, "Ambiguous installed image. Stop and inspect the backup.")
    return matches[0]


def select(data, candidates, mode, profile, target=None):
    side, installed = identify(data, candidates)
    if len(candidates) == 2:
        check(mode == "direct" and profile in (None, "enhanced"), "Pair requires Direct Enhanced")
        names = [name for name, app in candidates.items() if image_role(app) == side]
        check(len(names) == 1, "Missing or ambiguous pair target")
        filename = names[0]
    else:
        profile = profile or "stock"
        filename = f"{mode}-{side}" + (f"-{profile}" if mode == "direct" and side == "left" else "") + ".uf2"
    check(filename in candidates, "Unsupported transition")
    if target is not None:
        check(filename == target, f"Incorrect target. Expected {filename}")
    start = (0xdc000 if mode == "direct" else 0xe3000) - 0x1000
    blank = data[start:start + 0x7000] == b"\xff" * 0x7000
    check(blank or installed != "unlisted-build", "Unlisted build with occupied settings. Review before reuse.")
    check(blank or installed != "working", "Nonblank destination on legacy device. Review before reuse.")
    check(not installed.startswith("prior-") or mode == "direct" or blank,
          "Review occupied dongle settings before switching from prior Direct Stock.")
    return side, installed, filename, blank


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path, help="One bootloader CURRENT.UF2 or its private backup")
    parser.add_argument("bundle", type=Path, help="Directory containing all candidates and SHA256SUMS")
    parser.add_argument("--mode", choices=("direct", "dongle"), default="direct")
    parser.add_argument("--profile", choices=PROFILES, help="Defaults to Enhanced for pairs and Stock for suites")
    parser.add_argument("--target", help="Optionally require this exact candidate filename")
    args = parser.parse_args()
    data = export_data(args.current.read_bytes())
    side, installed, filename, blank = select(data, package(args.bundle), args.mode, args.profile, args.target)
    print(f"Hatsu {side} / {installed} / settings bank {'blank' if blank else 'in use'}")
    print(f"Matching file: {filename}")
    if args.mode == "dongle":
        print(f"Separate XIAO receiver: dongle-xiao-{args.profile or 'stock'}.uf2")
    print("Read-only check complete. No firmware or settings written.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
