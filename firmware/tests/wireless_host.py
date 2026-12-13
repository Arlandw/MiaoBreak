"""Exercise the C GATT callbacks with Companion and a simulated Studio backend."""
import ctypes as c
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "companion"))
import device, keymap, wireless
from test_keymap import FakePort

source = (root / "firmware/boards/angrymiao/hatsu/wireless.c").read_text()
with tempfile.TemporaryDirectory() as tmp:
    Path(tmp, "transport.inc").write_text(
        source[source.index("#define DENY"):source.index("ZMK_RPC_TRANSPORT(hatsu_gatt")])
    so = str(Path(tmp, "radio.so"))
    subprocess.run(["cc", "-shared", "-Wall", "-Werror", "-fPIC", "-I", tmp,
                    str(Path(__file__).with_suffix(".c")), "-o", so], check=True)
    lib = c.CDLL(so)
    lib.guards()

original = keymap.reference()
original.update(controller=device.DIRECT, identity=device.sha256(b"keyboard").hexdigest())
peer = FakePort(original)


class Radio:
    async def connect(self):
        pass

    def close(self):
        pass

    async def write(self, i, data):
        assert i == 5 and lib.send_chunk(bytes(data), len(data)) == len(data)
        buf = c.create_string_buffer(128)
        n = lib.take_frame(buf)
        if n:
            peer.write(buf.raw[:n])
            lib.respond(peer.pending, len(peer.pending))
            lib.respond(b"\xab\x12\x00\xad", 4)

    async def read(self, i):
        assert i == 5
        buf = c.create_string_buffer(24)
        n = lib.read_chunk(buf)
        assert 0 < n <= 24
        return buf.raw[:n]


with patch.object(wireless, "Link", return_value=Radio()):
    endpoint = wireless.PREFIX + "test"
    assert device.studio(endpoint) == original
    draft = deepcopy(original)
    keys = draft["layers"][0]["bindings"]
    keys[13], keys[19] = keys[19], keys[13]
    assert device.apply_layout(endpoint, original, draft, lambda snapshot: None) == draft
    assert device.studio(endpoint) == draft
print("Wireless guards, framing, interleaved notifications and layout save/readback passed")
