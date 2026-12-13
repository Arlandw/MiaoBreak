"""Offline integration checks. Run in a west workspace after the radio build."""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
import struct
import subprocess
import sys
import unittest

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC))
from preflight import export_data, identify, package, select
from verify import application, package_output


def export(app, occupied=False):
    image = app.ljust(0xe9000, b"\xff")
    if occupied:
        image[0xdb000] = 0
    raw = bytearray()
    for i in range(3728):
        header = struct.pack("<8I", 0x0a324655, 0x9e5d5157, 0x2000, 0x1000 + 256*i,
                             256, i, 3728, 0x23a400b7)
        raw.extend(header + image[256*i:256*i+256] + bytes(220) + bytes.fromhex("306fb10a"))
    return raw


class Pairs(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root / "gauge-wake-pair"
        self.raw = {side: Path(f"radio-{side}/zephyr/zmk.uf2").read_bytes()
                    for side in ("left", "right")}
        self.make_pair()

    def make_pair(self):
        files = {f"gauge-wake-{s}.uf2": raw for s, raw in self.raw.items()}
        sums = "".join(f"{sha256(raw).hexdigest()}  {n}\n" for n, raw in files.items())
        package_output(self.bundle, files, sums)

    def test_current(self):
        candidates = package(self.bundle)
        for side, other in (("left", "right"), ("right", "left")):
            for occupied in (True, False):
                name = f"gauge-wake-{side}.uf2"
                raw = export(candidates[name], occupied)
                data = export_data(raw)
                self.assertEqual(select(data, candidates, "direct", None),
                                 (side, name, name, not occupied))
                with self.assertRaises(ValueError):
                    select(data, candidates, "direct", "enhanced", f"gauge-wake-{other}.uf2")
                with self.assertRaises(ValueError):
                    select(data, candidates, "dongle", None)
                path = self.root / "CURRENT.UF2"
                path.write_bytes(raw)
                result = subprocess.run([sys.executable, "-B", SRC / "preflight.py", path, self.bundle],
                                        check=True, capture_output=True, text=True)
                self.assertIn(f"Matching file: {name}", result.stdout)
                self.assertEqual(path.read_bytes(), raw)

    def test_unlisted(self):
        candidates = package(self.bundle)
        for side, raw in self.raw.items():
            app = application(raw, side)
            app[1024] ^= 1
            data = export_data(export(app))
            with self.assertWarnsRegex(UserWarning, "Unlisted"):
                self.assertEqual(identify(data, candidates), (side, "unlisted-build"))
            with self.assertWarns(UserWarning), self.assertRaisesRegex(ValueError, "occupied"):
                select(export_data(export(app, True)), candidates, "direct", None)
            for offset in range(0, 16, 4):
                bad = data.copy()
                struct.pack_into("<I", bad, offset, 0)
                with self.assertRaises(ValueError):
                    identify(bad, candidates)
            with self.assertRaises(ValueError):
                bad = data.copy()
                struct.pack_into("<I", bad, 4, 0x91001)
                identify(bad, candidates)
            markers = b"Hatsu Left\0Hatsu Right\0"
            data[0x90000:0x90000+len(markers)] = markers
            with self.assertRaises(ValueError):
                identify(data, candidates)

    def test_swapped_and_manifest(self):
        self.raw["left"], self.raw["right"] = self.raw["right"], self.raw["left"]
        self.make_pair()
        with self.assertRaises(ValueError):
            package(self.bundle)
        manifest = self.bundle / "SHA256SUMS"
        text = manifest.read_text()
        for bad in (text + text, text.replace("gauge-wake-left", "../left"),
                    text.replace("gauge-wake-right", "radio-right"), text.splitlines()[0]):
            manifest.write_text(bad)
            with self.assertRaises(ValueError):
                package(self.bundle)

    def test_guards(self):
        (self.root / "CURRENT.UF2").touch()
        with self.assertRaisesRegex(ValueError, "Refusing bootloader drive"):
            package_output(self.root / "sub" / "radio-pair", {}, "")
        self.assertFalse((self.root / "sub").exists())
        for side in self.raw:
            name = f"radio-{side}"
            (self.root / name).symlink_to(Path(name).resolve(), target_is_directory=True)
        command = [sys.executable, "-B", SRC / "verify_companion.py", "radio"]
        subprocess.run(command + ["--check-only"], cwd=self.root, capture_output=True, check=True)
        self.assertFalse((self.root / "radio-pair").exists())
        fail = subprocess.run(command, cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(fail.returncode, 0)
        self.assertIn("Refusing bootloader drive", fail.stderr)
        self.assertFalse((self.root / "radio-pair").exists())


if __name__ == "__main__":
    unittest.main()
