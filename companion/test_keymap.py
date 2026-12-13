from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

from hatsu import Window, QApplication, Editor, Qt
import device
from device import field, fields
import keymap


def encode_layers(snapshot):
    data = b""
    for layer in snapshot["layers"]:
        raw = field(1,layer["id"]) + field(2,layer["name"].encode())
        for k,a,b in layer["bindings"]:
            raw += field(3, field(1,k*2) + field(2,a) + field(3,b))
        data += field(1,raw)
    return data


class FakePort:
    def __init__(self, original):
        self.live = deepcopy(original)
        self.saved = deepcopy(original)
        self.dirty = False
        self.locked = False
        self.reject_at = self.fail_save = 0
        self.ops = []
        self.pending = b""

    def __enter__(self):
        return self

    def __exit__(self,*args):
        pass

    def handle(self,sub,method,value):
        if sub == 3:
            if method == 1:
                return field(1,b"Hatsu Left")+field(2,b"keyboard")
            return int(not self.locked)
        if sub == 4:
            if method == 1:
                return b"".join(field(1,k) for k in self.live["behaviors"])
            k = dict(fields(value))[1]
            return field(1,k)+field(2,self.live["behaviors"][k].encode())
        assert sub == 5
        if method == 1:
            return encode_layers(self.live)
        if method == 3:
            return int(self.dirty)
        self.ops.append(method)
        if method == 2:
            if self.reject_at == len(self.ops):
                return 3
            req = dict(fields(value))
            b = dict(fields(req[3]))
            layer = next(l for l in self.live["layers"] if l["id"]==req[1])
            layer["bindings"][req[2]] = [b[1]//2,b[2],b[3]]
            self.dirty = True
            return 0
        if method == 4:
            if self.fail_save:
                raise OSError("USB lost")
            self.saved = deepcopy(self.live)
            self.dirty = False
            return field(1,1)
        assert method == 5
        self.live = deepcopy(self.saved)
        self.dirty = False
        return 1

    def write(self,packet):
        assert packet[0]==171 and packet[-1]==173
        raw = iter(packet[1:-1])
        data = bytes(next(raw) if c==172 else c for c in raw)
        (tag,seq),(sub,body) = fields(data)
        (method,value), = fields(body)
        response = self.handle(sub,method,value)
        frame = field(1,field(1,seq)+field(sub,field(method,response)))
        self.pending = bytes([171])+b"".join((bytes([172,c]) if c in (171,172,173) else bytes([c]))
                                            for c in frame)+bytes([173])
        return len(packet)

    @property
    def in_waiting(self):
        return min(7,len(self.pending))

    def read(self,n):
        result,self.pending = self.pending[:n],self.pending[n:]
        return result


class KeymapTests(TestCase):
    def setUp(self):
        raw = keymap.reference()
        raw.update(controller=device.DIRECT,identity=device.sha256(b"keyboard").hexdigest())
        self.original = raw
        self.port = FakePort(raw)
        self.draft = deepcopy(raw)
        keys = self.draft["layers"][0]["bindings"]
        keys[13],keys[19] = keys[19],keys[13]
        self.backup = Mock()
        for m in (patch.object(device,"Serial",return_value=self.port),patch.object(device.time,"sleep")):
            m.start()
            self.addCleanup(m.stop)

    def apply(self):
        return device.apply_layout("mock",self.original,self.draft,self.backup)

    def test_full_transaction(self):
        self.assertEqual(self.apply(),self.draft)
        self.assertEqual(self.port.ops,[2,2,4])
        self.backup.assert_called_once_with(self.original)
        self.assertEqual(self.port.saved,self.draft)

    def test_aborted_batch(self):
        self.port.reject_at = 2
        with self.assertRaisesRegex(ValueError,"Original layout verified"):
            self.apply()
        self.assertEqual(self.port.ops,[2,2,5])
        self.assertEqual(self.port.live,self.original)

    def test_save_timeout_no_retry(self):
        self.port.fail_save = True
        with self.assertRaisesRegex(IOError,"unconfirmed"):
            self.apply()
        self.assertEqual(self.port.ops,[2,2,4])

    def test_refuse_dirty_locked_stale_or_different_controller(self):
        self.port.dirty = True
        with self.assertRaisesRegex(ValueError,"pending"):
            self.apply()
        self.port.dirty = False
        self.port.locked = True
        with self.assertRaisesRegex(ValueError,"Unlock"):
            self.apply()
        self.port.locked = False
        self.original["identity"] = "different"
        with self.assertRaisesRegex(ValueError,"changed"):
            self.apply()
        self.original["identity"] = self.port.live["identity"]
        self.port.live = self.draft
        with self.assertRaisesRegex(ValueError,"changed"):
            self.apply()
        self.assertFalse(self.port.ops)

    def test_backup_failure(self):
        self.backup.side_effect = IOError("full")
        with self.assertRaises(IOError):
            self.apply()
        self.assertFalse(self.port.ops)

    def test_no_unlock_route(self):
        self.draft["layers"][2]["bindings"][7] = self.draft["layers"][2]["bindings"][0]
        with self.assertRaisesRegex(ValueError,"Unlock"):
            self.apply()
        self.assertFalse(self.port.ops)

    def test_backup_profile(self):
        with TemporaryDirectory() as d:
            p = keymap.backup(Path(d),self.original)
            data = json.loads(p.read_text())
            self.assertNotIn("identity",data)
            self.assertEqual(keymap.load_profile(self.draft,data),self.original)
            data["layers"][0]["bindings"][0][1] = -1
            with self.assertRaises(ValueError):
                keymap.load_profile(self.draft,data)

    def test_offline_edits_only(self):
        live = deepcopy(self.original)
        keys = live["layers"][1]["bindings"]
        keys[0],keys[1] = keys[1],keys[0]
        result = keymap.rebase(self.original,self.draft,live)
        self.assertEqual(result["layers"][1],live["layers"][1])
        self.assertEqual(len(keymap.changes(live,result)),2)

    def test_studio_framing(self):
        for value in (171,172,173,255):
            self.assertEqual(device.rpc(self.port,value,3,2),1)

    def test_editor(self):
        app = QApplication.instance() or QApplication([])
        w = Window(False)
        self.addCleanup(w.close)
        e = Editor(w)
        e.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        e.show()
        app.processEvents()
        self.assertFalse(e.apply.isEnabled())
        e.reset(self.original)
        e.swap(13,19)
        self.assertTrue(e.apply.isEnabled())
        self.assertEqual(e.draft,self.draft)
        e.undo.click()
        self.assertEqual(e.draft,self.original)
        e.redo.click()
        self.assertEqual(e.draft,self.draft)
        e.search.setText("A")
        e.hold.setCurrentIndex(9)
        e.assign.click()
        keymap.validate(e.original,e.draft)
        self.assertEqual(e.binding.text(),"Hold Ctrl / tap A")
        e.defaults()
        self.assertEqual(e.draft,self.original)
        e.reject()
