"""No pairing or hardware I/O. Run Studio transactions over a fragmented GATT peer."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch, Mock
import struct
import zlib
import actions
import device
import keymap
import wireless
from test_keymap import FakePort
from test_actions import sample

ENDPOINT = wireless.PREFIX+"test"
PATH = ENDPOINT.encode()


class Peer:
    def __init__(self):
        self.layout = keymap.reference()
        self.layout.update(controller=device.DIRECT,identity=device.sha256(b"keyboard").hexdigest())
        self.studio = FakePort(self.layout)
        self.tx = bytearray()
        self.profile = actions.encode(actions.blank())
        self.stage = bytearray()
        self.cursor = 0
        self.word,self.sleep = device.DEFAULT
        self.flags = 31
        self.ops = []
        self.closed = False

    async def connect(self):
        self.closed = False

    def close(self):
        self.closed = True

    async def write(self,i,data):
        self.ops.append((i,data))
        assert self.flags&1 and len(data)<=20
        if i==5:
            if not data[0]:
                self.pos = int.from_bytes(data[1:],"little")
                return
            if data[1]==0:
                self.tx.clear()
                self.pos = 0
            assert data[1]==len(self.tx)
            self.tx.extend(data[2:])
            if len(self.tx)==data[0]:
                self.studio.write(self.tx)
        elif i==1:
            self.word,self.sleep = struct.unpack_from("<IB",data,4)
        else:
            assert i==4
            if data[2]==0:
                self.cursor = data[3]
            elif data[2]==1:
                if data[3]==1:
                    self.stage.clear()
                self.stage.extend(data[4:])
            else:
                assert struct.unpack_from("<II",data,4)==(zlib.crc32(self.profile),zlib.crc32(self.stage))
                self.profile = bytes(self.stage)
                self.cursor = 0

    async def read(self,i):
        if i==1:
            return device.MAGIC+struct.pack("<I8B",self.word,self.sleep,80,75,self.flags,1,0,1,1)
        if i==2:
            return bytes([2,72,66,1])+bytes(12)
        if i==4:
            if self.cursor:
                return bytes([4,1,self.cursor,0])+self.profile[(self.cursor-1)*12:self.cursor*12]
            return bytes([4,1,0,0])+struct.pack("<II4x",zlib.crc32(self.profile),zlib.crc32(self.profile))
        reply = self.studio.pending
        return struct.pack("<HH",len(reply),self.pos)+reply[self.pos:self.pos+16]


class WirelessTests(TestCase):
    def test_incomplete_service_reopens_before_io(self):
        class Partial(Peer):
            async def connect(self):
                raise wireless.IncompleteService()

        first, second = Partial(), Peer()
        with patch.object(wireless, "Link", side_effect=[first, second]):
            with wireless.Port(ENDPOINT) as port:
                self.assertTrue(first.closed)
                self.assertIs(port.link, second)
                self.assertEqual(first.ops, [])
            self.assertTrue(second.closed)

    def setUp(self):
        self.peer = Peer()
        self.link = patch.object(wireless,"Link",return_value=self.peer)
        self.link.start()
        self.addCleanup(self.link.stop)

    def test_windows_auto_and_usb_priority(self):
        with patch.object(device.sys,"platform","win32"), patch.object(device,"comports",return_value=[]), \
             patch.object(device.hid,"enumerate",return_value=[]) as devices, \
             patch.object(wireless,"discover",return_value=ENDPOINT) as find:
            self.assertEqual(device.controller(),(device.DIRECT,ENDPOINT,PATH))
            self.assertEqual(device.discover(),(False,None,None))
            devices.return_value = [dict(product_string=device.DIRECT,serial_number="test",
                                    interface_number=1,usage_page=0xff53,usage=1,path=b"usb")]
            self.assertEqual(device.controller(),(device.DIRECT,None,b"usb"))
            find.assert_called_once()

    def test_keymap_and_save(self):
        with patch.object(device.time,"sleep"):
            orig = device.studio(ENDPOINT)
            self.assertEqual(orig,self.peer.layout)
            draft = deepcopy(orig)
            keys = draft["layers"][0]["bindings"]
            keys[13],keys[19] = keys[19],keys[13]
            backup = Mock()
            self.assertEqual(device.apply_layout(ENDPOINT,orig,draft,backup),draft)
            backup.assert_called_once_with(orig)
            self.assertEqual(device.studio(ENDPOINT),draft)
            self.assertEqual(self.peer.studio.ops,[2,2,4])
            self.assertTrue(any(i==5 and data[0]==0 for i,data in self.peer.ops))
            self.assertTrue(any(i==5 and data[0] and data[1] for i,data in self.peer.ops))
            self.assertTrue(self.peer.closed)

    def test_settings(self):
        state = device.exchange(PATH,(10<<16,2),True)
        self.assertEqual(state["profile"],(10<<16,2))
        self.assertEqual((state["left"],state["right"]),(80,75))
        self.assertIn("samples",state)
        with patch.object(device,"controller",return_value=(device.DIRECT,ENDPOINT,PATH)):
            before,pending,path = actions.exchange(with_path=True)
            self.assertFalse(pending)
            self.assertEqual(actions.exchange(actions.encode(before),actions.encode(sample()),expected=path),
                             (sample(),False))
            with self.assertRaises(ValueError):
                actions.exchange(expected=b"other")
        self.assertTrue(self.peer.closed)

    def test_locked_or_unlinked(self):
        for flags in [30,29]:
            self.peer.flags = flags
            with self.assertRaises(ValueError):
                device.exchange(PATH,device.DEFAULT)
        self.assertFalse(self.peer.ops)

    def test_malformed_and_interrupted(self):
        with wireless.Port(ENDPOINT) as port:
            for reply in [bytes([5,0,1,0,0]),bytes([255,255,0,0,1]),b"short",
                          bytes([3,0,0,0,0,0,0])]:
                async def invalid(i):
                    return reply
                self.peer.read = invalid
                with self.assertRaises(IOError):
                    device.rpc(port,1,3,1)
            async def lost(i,data):
                raise IOError("link lost")
            self.peer.write = lost
            with self.assertRaisesRegex(IOError,"link lost"):
                device.rpc(port,1,3,1)
        self.assertTrue(self.peer.closed)
