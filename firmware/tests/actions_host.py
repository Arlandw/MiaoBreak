"""Run the Python transport against the C handlers in a Linux process."""
import ctypes as c
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from zlib import crc32

root = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"companion"))
import actions
from test_actions import sample

board = root/"firmware/boards/angrymiao/hatsu"
with tempfile.TemporaryDirectory() as tmp:
    for header in ("zephyr/kernel.h","zephyr/settings/settings.h","zephyr/sys/byteorder.h",
                   "zephyr/sys/crc.h","zmk/studio/core.h"):
        f = Path(tmp)/header
        f.parent.mkdir(exist_ok=True,parents=True)
        f.touch()
    so = Path(tmp)/"test.so"
    subprocess.run(["cc","-shared","-Wall","-Werror","-fPIC","-I",tmp,"-I",board,
                    Path(__file__).with_suffix(".c"),"-lz","-o",so],check=True)
    lib = c.CDLL(str(so))


class Controller:
    def send_feature_report(self,msg):
        assert len(msg)==16
        if lib.actions_set(msg):
            raise IOError("Rejected")
        return 16

    def get_feature_report(self,index,n):
        assert (index,n)==(4,16)
        out = c.create_string_buffer(16)
        lib.report(out)
        return out.raw


dev = Controller()
writes = c.c_int.in_dll(lib,"writes")
lib.hatsu_actions_init()
initial = actions.encode(actions.blank())
draft = actions.encode(sample())
assert actions.transfer(dev)==(actions.blank(),False)
occupied = c.c_int.in_dll(lib,"occupied")
fail_save = c.c_int.in_dll(lib,"fail_save")
def active():
    return bytes((c.c_uint8*324).in_dll(lib,"active"))

for cause in range(1,6):
    occupied.value = cause
    fail_save.value = int(cause==5)
    try:
        actions.transfer(dev,initial,draft)
        raise AssertionError("unsafe write")
    except IOError as exc:
        assert isinstance(exc,actions.ActionsBusy)==(cause!=5)
    assert writes.value==0 and active()==initial
    assert actions.transfer(dev)==(actions.blank(),False)
occupied.value = fail_save.value = 0
assert actions.transfer(dev,initial,draft)==(sample(),False)
assert writes.value==1
assert active()==draft
try:
    actions.transfer(dev,initial,initial)
    raise AssertionError("stale save")
except ValueError:
    pass
lib.reboot()
assert bytes((c.c_uint8*324).in_dll(lib,"active"))==draft
assert actions.transfer(dev,draft,draft)==(sample(),False)
assert writes.value==1
assert lib.actions_set(bytes([4,1,1,2])+bytes(12))<0
for offset,val in ((4,1),(14,13),(222,1),(284,48),(287,120)):
    bad = bytearray(draft)
    bad[offset] = val
    for i in range(27):
        dev.send_feature_report(bytes([4,1,1,i+1])+bytes(bad[i*12:i*12+12]))
    assert lib.actions_set(struct.pack("<4BIII",4,1,2,0,crc32(draft),crc32(bad),0))<0
assert writes.value==1
assert actions.transfer(dev)==(sample(),False)
assert actions.transfer(dev,draft,initial)==(actions.blank(),False)
assert writes.value==2 and active()==initial
print("Direct Actions live activation, busy guards, failures, reboot, stale and invalid writes passed")
