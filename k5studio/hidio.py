"""Raw HID access to the Xtrfy K5's configuration interface, stdlib only."""
import ctypes as C
from ctypes import wintypes as W

VID, PID = 0x1C6C, 0xC00C
REPORT = 64  # payload bytes; Windows adds a leading report-id byte (always 0)

_hid = C.WinDLL("hid")
_setup = C.WinDLL("setupapi", use_last_error=True)
_k32 = C.WinDLL("kernel32", use_last_error=True)

INVALID = C.c_void_p(-1).value
ERROR_IO_PENDING = 997
FILE_FLAG_OVERLAPPED = 0x40000000


class GUID(C.Structure):
    _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]


class IfaceData(C.Structure):
    _fields_ = [("cb", W.DWORD), ("guid", GUID), ("flags", W.DWORD), ("res", C.c_void_p)]


class Attributes(C.Structure):
    _fields_ = [("cb", W.DWORD), ("vid", W.WORD), ("pid", W.WORD), ("ver", W.WORD)]


class Caps(C.Structure):
    _fields_ = [("usage", W.WORD), ("page", W.WORD), ("in_len", W.WORD),
                ("out_len", W.WORD), ("feat_len", W.WORD), ("rest", W.WORD * 27)]


class Overlapped(C.Structure):
    _fields_ = [("internal", C.c_void_p), ("high", C.c_void_p), ("off", W.DWORD),
                ("offhigh", W.DWORD), ("event", W.HANDLE)]


_setup.SetupDiGetClassDevsW.restype = C.c_void_p
_setup.SetupDiGetClassDevsW.argtypes = [C.c_void_p, W.LPCWSTR, W.HWND, W.DWORD]
_setup.SetupDiEnumDeviceInterfaces.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, W.DWORD, C.c_void_p]
_setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p]
_setup.SetupDiDestroyDeviceInfoList.argtypes = [C.c_void_p]
_k32.CreateFileW.restype = C.c_void_p
_k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
_k32.CloseHandle.argtypes = [C.c_void_p]
_k32.CreateEventW.restype = _k32.CreateMutexW.restype = C.c_void_p
_k32.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]
_k32.ReleaseMutex.argtypes = [C.c_void_p]
_k32.CreateEventW.argtypes = [C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
_k32.WaitForSingleObject.argtypes = [C.c_void_p, W.DWORD]
_k32.GetOverlappedResult.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(W.DWORD), W.BOOL]
_k32.CancelIoEx.argtypes = [C.c_void_p, C.c_void_p]
for _f in (_k32.ReadFile, _k32.WriteFile):
    _f.argtypes = [C.c_void_p, C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p]
_hid.HidD_GetAttributes.argtypes = [C.c_void_p, C.c_void_p]
_hid.HidD_GetPreparsedData.argtypes = [C.c_void_p, C.c_void_p]
_hid.HidD_FreePreparsedData.argtypes = [C.c_void_p]
_hid.HidP_GetCaps.argtypes = [C.c_void_p, C.c_void_p]


class DeviceError(Exception):
    pass


def _paths():
    guid = GUID()
    _hid.HidD_GetHidGuid(C.byref(guid))
    info = _setup.SetupDiGetClassDevsW(C.byref(guid), None, None, 0x12)
    try:
        i = 0
        while True:
            d = IfaceData()
            d.cb = C.sizeof(d)
            if not _setup.SetupDiEnumDeviceInterfaces(info, None, C.byref(guid), i, C.byref(d)):
                return
            i += 1
            need = W.DWORD()
            _setup.SetupDiGetDeviceInterfaceDetailW(info, C.byref(d), None, 0, C.byref(need), None)
            if need.value < 8:
                continue  # it vanished while we were looking
            buf = C.create_string_buffer(need.value)
            C.cast(buf, C.POINTER(W.DWORD))[0] = 8 if C.sizeof(C.c_void_p) == 8 else 6
            if _setup.SetupDiGetDeviceInterfaceDetailW(info, C.byref(d), buf, need, None, None):
                yield C.wstring_at(C.addressof(buf) + 4)
    finally:
        _setup.SetupDiDestroyDeviceInfoList(info)


def find_all():
    """Paths of the configuration interface of every K5 plugged in."""
    found = []
    tag = f"vid_{VID:04x}&pid_{PID:04x}"
    for path in _paths():
        if tag not in path.lower():
            continue
        h = _k32.CreateFileW(path, 0, 3, None, 3, 0, None)
        if h == INVALID:
            continue
        try:
            a = Attributes()
            a.cb = C.sizeof(a)
            pre = C.c_void_p()
            if not _hid.HidD_GetAttributes(h, C.byref(a)) or (a.vid, a.pid) != (VID, PID):
                continue
            if not _hid.HidD_GetPreparsedData(h, C.byref(pre)):
                continue
            caps = Caps()
            _hid.HidP_GetCaps(pre, C.byref(caps))
            _hid.HidD_FreePreparsedData(pre)
            if (caps.page, caps.usage, caps.in_len, caps.out_len) == (1, 0, 65, 65):
                found.append(path)
        finally:
            _k32.CloseHandle(h)
    return found


def find():
    """Path of the K5's configuration interface, or None."""
    return next(iter(find_all()), None)


class Device:
    """The open keyboard. Only one program at a time: replies don't say which request they answer."""

    def __init__(self):
        self._h = None
        self._lock = _k32.CreateMutexW(None, False, "Local\\JamesCupps.K5Studio.device")
        if _k32.WaitForSingleObject(self._lock, 5000) not in (0, 0x80):  # 0x80: its last owner crashed
            _k32.CloseHandle(self._lock)
            raise DeviceError("Another copy of K5 Studio is using the keyboard.")
        try:
            paths = find_all()
            if not paths:
                raise DeviceError("Xtrfy K5 not found. Is it plugged in?")
            if len(paths) > 1:
                raise DeviceError("More than one K5 is plugged in. Unplug all but the one to change.")
            h = _k32.CreateFileW(paths[0], 0xC0000000, 3, None, 3, FILE_FLAG_OVERLAPPED, None)
            if h == INVALID:
                raise DeviceError(f"Could not open the keyboard (Windows error {C.get_last_error()})")
            self._h = h
        except BaseException:
            self.close()
            raise

    def close(self):
        if self._h:
            _k32.CloseHandle(self._h)
            self._h = None
        if self._lock:
            _k32.ReleaseMutex(self._lock)
            _k32.CloseHandle(self._lock)
            self._lock = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _io(self, fn, buf, timeout_ms):
        """Run one overlapped transfer. Returns the byte count, or None on timeout."""
        ov = Overlapped()
        ov.event = _k32.CreateEventW(None, True, False, None)
        n = W.DWORD()
        try:
            if not fn(self._h, buf, len(buf), None, C.byref(ov)):
                err = C.get_last_error()
                if err != ERROR_IO_PENDING:
                    raise DeviceError(f"USB transfer failed (Windows error {err})")
                if _k32.WaitForSingleObject(ov.event, timeout_ms) != 0:
                    _k32.CancelIoEx(self._h, C.byref(ov))
                    # Wait for the cancel: the kernel owns buf until it completes.
                    if not _k32.GetOverlappedResult(self._h, C.byref(ov), C.byref(n), True):
                        return None
            if not _k32.GetOverlappedResult(self._h, C.byref(ov), C.byref(n), True):
                raise DeviceError(f"USB transfer failed (Windows error {C.get_last_error()})")
            return n.value
        finally:
            _k32.CloseHandle(ov.event)

    def write(self, payload, timeout_ms=1000):
        if len(payload) > REPORT:
            raise ValueError("payload too long")
        buf = C.create_string_buffer(b"\0" + bytes(payload).ljust(REPORT, b"\0"), REPORT + 1)
        if self._io(_k32.WriteFile, buf, timeout_ms) is None:
            raise DeviceError("The keyboard did not accept the command in time")

    def read(self, timeout_ms=1000):
        buf = C.create_string_buffer(REPORT + 1)
        n = self._io(_k32.ReadFile, buf, timeout_ms)
        return None if n is None else buf.raw[1:n]
