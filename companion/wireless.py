"""Windows Direct Companion transport. Discover already-connected devices only.

One short-lived GATT session per operation. The Qt worker owns both the
WinRT handles and its asyncio loop. No persistent connections or pairing.
"""
import asyncio
from contextlib import closing
import struct
import time
from uuid import UUID

PREFIX = "hatsu-ble:"
SERVICE = UUID("74530000-7e15-49a0-997a-115cacc44182")
CHAR = {i: UUID(f"7453000{i}-7e15-49a0-997a-115cacc44182") for i in (1,2,4,5)}


def runtime_check():
    """Exercise the packaged WinRT bindings without opening any device."""
    from winrt.windows.devices.bluetooth import BluetoothLEDevice, BluetoothConnectionStatus
    from winrt.windows.devices.enumeration import DeviceInformation
    from winrt.windows.devices.bluetooth.genericattributeprofile import GattWriteOption
    from winrt.windows.storage.streams import DataWriter
    BluetoothLEDevice.get_device_selector_from_connection_status(BluetoothConnectionStatus.CONNECTED)
    with closing(DataWriter()) as writer:
        writer.write_bytes(b"Hatsu")
        if bytes(writer.detach_buffer()) != b"Hatsu":
            raise RuntimeError("Bluetooth runtime error")


async def discover_connected():
    from winrt.windows.devices.bluetooth import BluetoothLEDevice, BluetoothConnectionStatus
    from winrt.windows.devices.enumeration import DeviceInformation
    selector = BluetoothLEDevice.get_device_selector_from_connection_status(BluetoothConnectionStatus.CONNECTED)
    items = await DeviceInformation.find_all_async_aqs_filter(selector)
    ids = {item.id for item in items if item.name == "Hatsu Left"}
    if len(ids)>1:
        raise ValueError("Select one Hatsu Bluetooth connection and refresh.")
    if ids:
        return PREFIX + ids.pop()


def discover():
    async def find():
        return await asyncio.wait_for(discover_connected(),4)
    try:
        return asyncio.run(find())
    except (OSError,TimeoutError):
        return None


class IncompleteService(IOError):
    """Discovery failed before a transaction began."""


class Link:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.device = self.service = None
        self.chars = {}

    async def connect(self):
        from winrt.windows.devices.bluetooth import BluetoothLEDevice, BluetoothConnectionStatus, BluetoothCacheMode
        self.device = await BluetoothLEDevice.from_id_async(self.endpoint.removeprefix(PREFIX))
        d = self.device
        if (not d or d.name!="Hatsu Left" or not d.device_information.pairing.is_paired or
                d.connection_status!=BluetoothConnectionStatus.CONNECTED):
            raise IOError("Connect your paired Hatsu Left with Dot + X and refresh.")
        for mode in (BluetoothCacheMode.CACHED,BluetoothCacheMode.UNCACHED):
            result = await d.get_gatt_services_for_uuid_with_cache_mode_async(SERVICE,mode)
            if result.status==0 and len(result.services)==1:
                self.service = result.services[0]
                break
        if self.service is None:
            raise IOError("Wireless editing needs Direct v1.2 on Hatsu Left. USB remains available.")
        result = await self.service.get_characteristics_async()
        # Windows occasionally returns a partial cache after a service change.
        # Rediscover before starting a transaction. Never replay writes.
        if result.status != 0 or not set(CHAR.values()).issubset(c.uuid for c in result.characteristics):
            result = await self.service.get_characteristics_with_cache_mode_async(BluetoothCacheMode.UNCACHED)
        if result.status==0:
            by_uuid = {c.uuid:c for c in result.characteristics}
            self.chars = {i:by_uuid[u] for i,u in CHAR.items() if u in by_uuid}
        if self.chars.keys()!=CHAR.keys():
            raise IncompleteService("Incomplete Hatsu Bluetooth service. Reconnect and refresh.")

    def close(self):
        self.chars.clear()
        try:
            if self.service is not None:
                self.service.close()
        finally:
            if self.device is not None:
                self.device.close()
            self.service = self.device = None

    async def read(self,index):
        from winrt.windows.devices.bluetooth import BluetoothCacheMode
        result = await self.chars[index].read_value_with_cache_mode_async(BluetoothCacheMode.UNCACHED)
        if result.status!=0:
            raise IOError("Bluetooth read failed. Select this computer with Dot + X and unlock with Dot + U.")
        return bytes(result.value)

    async def write(self,index,data):
        from winrt.windows.devices.bluetooth.genericattributeprofile import GattWriteOption
        from winrt.windows.storage.streams import DataWriter
        with closing(DataWriter()) as writer:
            writer.write_bytes(data)
            status = await self.chars[index].write_value_with_option_async(
                writer.detach_buffer(),GattWriteOption.WRITE_WITH_RESPONSE)
        if status!=0:
            raise IOError("Bluetooth write unconfirmed. Check Dot + U and read back before retrying.")


class Port:
    """Adapt acknowledged GATT transfers to Companion's existing HID and Studio APIs."""
    def __init__(self, name=None):
        self.name = name
        self.link = self.loop = None
        self.buffer = bytearray()

    def call(self, task):
        async def run():
            return await asyncio.wait_for(task,10)
        return self.loop.run_until_complete(run())

    def open_path(self, path):
        self.name = path.decode()
        self.__enter__()

    def __enter__(self):
        if not self.name.startswith(PREFIX):
            raise ValueError("Expected a Bluetooth controller.")
        self.loop = asyncio.new_event_loop()
        self.link = Link(self.name)
        try:
            try:
                self.call(self.link.connect())
            except IncompleteService:
                # A concurrent Windows client may briefly own the service.
                self.link.close()
                self.call(asyncio.sleep(.35))
                self.link = Link(self.name)
                self.call(self.link.connect())
        except Exception:
            self.close()
            raise
        return self

    def __exit__(self,*args):
        self.close()

    def close(self):
        try:
            if self.link:
                self.link.close()
        finally:
            if self.loop:
                self.loop.close()
            self.link = self.loop = None

    def get_feature_report(self,index,size):
        if index not in (1,2,4) or size!=16:
            raise ValueError("Unsupported Bluetooth report.")
        data = self.call(self.link.read(index))
        if len(data)!=16 or data[0]!=index or (index==1 and not data[11]&16):
            raise IOError("Invalid wireless report.")
        return data

    def send_feature_report(self,data):
        if len(data)!=16 or data[0] not in (1,4):
            raise ValueError("Unsupported Bluetooth write.")
        self.call(self.link.write(data[0],bytes(data)))
        return len(data)

    async def transact(self,frame):
        if not 3<=len(frame)<=128 or frame[0]!=0xab or frame[-1]!=0xad:
            raise ValueError("Invalid Studio frame.")
        for pos in range(0,len(frame),18):
            await self.link.write(5,bytes([len(frame),pos])+frame[pos:pos+18])
        reply = bytearray()
        total = None
        deadline = time.monotonic()+8
        while time.monotonic()<deadline:
            if reply:
                await self.link.write(5,struct.pack("<BH",0,len(reply)))
            page = await self.link.read(5)
            if page==bytes(4) and not reply:
                await asyncio.sleep(.015)
                continue
            if not 5<=len(page)<=244:
                raise IOError("Missing Bluetooth response.")
            length,offset = struct.unpack_from("<HH",page)
            if (not 3<=length<=4096 or offset!=len(reply) or
                    total not in (None,length) or offset+len(page)-4>length):
                raise IOError("Inconsistent Bluetooth response.")
            total = length
            reply.extend(page[4:])
            if len(reply)==total:
                if reply[0]!=0xab or reply[-1]!=0xad:
                    raise IOError("Incomplete Bluetooth frame.")
                return reply
        raise TimeoutError("Wireless Studio timed out. Check the connection and read again.")

    def write(self,data):
        self.buffer = self.call(self.transact(data))
        return len(data)

    @property
    def in_waiting(self):
        return len(self.buffer)

    def read(self,size):
        if not self.buffer:
            raise IOError("Bluetooth Studio returned no matching reply. Read again.")
        data = self.buffer[:size]
        del self.buffer[:size]
        return bytes(data)
