"""
Bisukan suara per proses lewat Windows Core Audio (sama seperti Volume Mixer Windows).

Berbeda dengan mengubah MasterVolume di GlobalBasicSettings_13.xml (hanya dibaca Roblox saat
baru dibuka, lalu ditimpa lagi oleh Roblox saat ditutup), cara ini langsung berlaku ke jendela
Roblox yang SEDANG berjalan. Hanya memakai ctypes (tanpa paket tambahan).

Semua panggilan COM dijalankan di satu thread khusus (AudioMuteKeeper), tidak di thread UI.
"""

import ctypes
from ctypes import wintypes
import threading
from pathlib import Path
from typing import Callable, Iterable, Optional, Set

_ole32 = ctypes.OleDLL("ole32")

CLSCTX_ALL = 0x17
COINIT_MULTITHREADED = 0x0
E_RENDER = 0
DEVICE_STATE_ACTIVE = 0x1
RPC_E_CHANGED_MODE = -2147417850  # 0x80010106


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> GUID:
    g = GUID()
    _ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
    return g


CLSID_MMDeviceEnumerator = _guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_IMMDeviceEnumerator = _guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_IAudioSessionManager2 = _guid("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
IID_IAudioSessionControl2 = _guid("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
IID_ISimpleAudioVolume = _guid("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")

_PROTO_CACHE = {}


def _call(obj: ctypes.c_void_p, index: int, *args, argtypes=()):
    """Panggil method ke-`index` pada vtable antarmuka COM. HRESULT gagal -> OSError."""
    key = (index, argtypes)
    proto = _PROTO_CACHE.get(key)
    if proto is None:
        proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
        _PROTO_CACHE[key] = proto
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return proto(vtbl[index])(obj, *args)


def _release(obj: Optional[ctypes.c_void_p]):
    if obj and obj.value:
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])(obj)


def _query(obj: ctypes.c_void_p, iid: GUID) -> ctypes.c_void_p:
    out = ctypes.c_void_p()
    _call(obj, 0, ctypes.byref(iid), ctypes.byref(out), argtypes=(ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)))
    return out


def for_each_session(fn: Callable[[int, ctypes.c_void_p], None]):
    """
    Panggil fn(pid, ISimpleAudioVolume) untuk setiap sesi audio di semua perangkat output aktif.
    Wajib dipanggil dari thread yang sudah CoInitializeEx.
    """
    enum = ctypes.c_void_p()
    _ole32.CoCreateInstance(
        ctypes.byref(CLSID_MMDeviceEnumerator), None, CLSCTX_ALL, ctypes.byref(IID_IMMDeviceEnumerator), ctypes.byref(enum)
    )
    collection = ctypes.c_void_p()
    try:
        # IMMDeviceEnumerator::EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &collection)
        _call(enum, 3, E_RENDER, DEVICE_STATE_ACTIVE, ctypes.byref(collection),
              argtypes=(ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)))
        count = wintypes.UINT()
        _call(collection, 3, ctypes.byref(count), argtypes=(ctypes.POINTER(wintypes.UINT),))
        for i in range(count.value):
            device = ctypes.c_void_p()
            manager = ctypes.c_void_p()
            sessions = ctypes.c_void_p()
            try:
                _call(collection, 4, i, ctypes.byref(device), argtypes=(wintypes.UINT, ctypes.POINTER(ctypes.c_void_p)))
                # IMMDevice::Activate(IID_IAudioSessionManager2, CLSCTX_ALL, NULL, &manager)
                _call(device, 3, ctypes.byref(IID_IAudioSessionManager2), CLSCTX_ALL, None, ctypes.byref(manager),
                      argtypes=(ctypes.POINTER(GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
                # IAudioSessionManager2::GetSessionEnumerator(&sessions)
                _call(manager, 5, ctypes.byref(sessions), argtypes=(ctypes.POINTER(ctypes.c_void_p),))
                n = ctypes.c_int()
                _call(sessions, 3, ctypes.byref(n), argtypes=(ctypes.POINTER(ctypes.c_int),))
                for j in range(n.value):
                    control = ctypes.c_void_p()
                    control2 = None
                    volume = None
                    try:
                        _call(sessions, 4, j, ctypes.byref(control), argtypes=(ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)))
                        control2 = _query(control, IID_IAudioSessionControl2)
                        pid = wintypes.DWORD()
                        _call(control2, 14, ctypes.byref(pid), argtypes=(ctypes.POINTER(wintypes.DWORD),))
                        if pid.value:
                            volume = _query(control, IID_ISimpleAudioVolume)
                            fn(int(pid.value), volume)
                    except OSError:
                        pass
                    finally:
                        _release(volume)
                        _release(control2)
                        _release(control)
            except OSError:
                pass
            finally:
                _release(sessions)
                _release(manager)
                _release(device)
    finally:
        _release(collection)
        _release(enum)


def get_mute(volume: ctypes.c_void_p) -> bool:
    out = wintypes.BOOL()
    _call(volume, 6, ctypes.byref(out), argtypes=(ctypes.POINTER(wintypes.BOOL),))
    return bool(out.value)


def set_mute(volume: ctypes.c_void_p, mute: bool):
    _call(volume, 5, wintypes.BOOL(1 if mute else 0), None, argtypes=(wintypes.BOOL, ctypes.c_void_p))


class AudioMuteKeeper:
    """
    Menjaga semua sesi audio Roblox tetap bisu selama 'Bisukan Total' aktif, termasuk akun yang
    baru dibuka / dibuka ulang Watchdog. PID yang dikecualikan (Akun Utama) dibiarkan bersuara.

    Windows mengingat status bisu per aplikasi: Roblox berikutnya (termasuk yang dibuka di luar
    RbxDeck) mewarisi status jendela Roblox yang TERAKHIR DITUTUP. Karena itu:
    - saat Bisukan dimatikan / RbxDeck ditutup, semua sesi Roblox dibunyikan lagi;
    - sebelum RbxDeck menutup jendela Roblox, sesinya dibunyikan dulu (release_pids);
    - file penanda dipakai kalau RbxDeck sempat tertutup paksa saat masih membisukan: pada
      pembukaan berikutnya suara Roblox dipulihkan.
    """

    def __init__(
        self,
        roblox_pids: Callable[[], Iterable[int]],
        is_exempt: Callable[[int], bool],
        marker_path: str = ".rbxdeck_bisu",
        interval_sec: float = 3.0,
    ):
        self._roblox_pids = roblox_pids
        self._is_exempt = is_exempt
        self._marker = Path(marker_path)
        self._interval = interval_sec
        self._want_mute = False
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self.muted_pids: Set[int] = set()  # PID Roblox yang saat ini bisu karena RbxDeck
        self.audible_exempt: Set[int] = set()  # PID dikecualikan (Akun Utama) yang punya sesi suara
        self.last_error: str = ""
        self._closing: Set[int] = set()  # PID yang akan ditutup RbxDeck: jangan dibisukan lagi
        self._requests: list = []  # [(pids, Event)] minta dibunyikan sebelum ditutup
        # Sisa dari sesi RbxDeck sebelumnya yang tertutup paksa saat membisukan
        self._pending_restore = self._marker.exists()

    @property
    def active(self) -> bool:
        return self._want_mute

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="rbxdeck-audio")
        self._thread.start()

    def set_muted(self, mute: bool):
        with self._lock:
            if mute:
                self._want_mute = True
                self._pending_restore = False
                try:
                    self._marker.write_text("1", encoding="utf-8")
                except OSError:
                    pass
            else:
                # Hanya pulihkan kalau RbxDeck memang pernah membisukan (bisu manual pengguna di
                # Volume Mixer tidak disentuh).
                if self._want_mute or self._marker.exists():
                    self._pending_restore = True
                self._want_mute = False
        self._wake.set()

    def release_pids(self, pids: Iterable[int], timeout: float = 1.5):
        """Bunyikan lagi sesi PID ini lalu tunggu sebentar, dipanggil tepat sebelum RbxDeck menutupnya."""
        pids = {int(p) for p in pids if p}
        with self._lock:
            needed = bool(pids) and (self._want_mute or bool(self.muted_pids & pids))
            if not needed or not (self._thread and self._thread.is_alive()):
                return
            done = threading.Event()
            self._closing |= pids
            self._requests.append((pids, done))
        self._wake.set()
        done.wait(timeout)

    def wake(self):
        self._wake.set()

    def stop(self, restore: bool = True, timeout: float = 3.0):
        """Hentikan thread; restore=True membunyikan lagi semua sesi Roblox sebelum berhenti."""
        if restore:
            self.set_muted(False)
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def _loop(self):
        initialized = False
        try:
            _ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
            initialized = True
        except OSError:
            initialized = False
        try:
            while True:
                stopping = self._stop.is_set()
                try:
                    self._serve_release_requests()
                    self._apply_once()
                    self.last_error = ""
                except OSError as e:
                    self.last_error = str(e)
                except Exception as e:  # jangan sampai thread mati diam-diam selama AFK 24 jam
                    self.last_error = str(e)
                if stopping:
                    break
                self._wake.wait(self._interval)
                self._wake.clear()
        finally:
            if initialized:
                _ole32.CoUninitialize()

    def _serve_release_requests(self):
        with self._lock:
            requests, self._requests = self._requests, []
        if not requests:
            return
        wanted = set().union(*(p for p, _ in requests))
        try:
            for_each_session(lambda pid, v: set_mute(v, False) if pid in wanted and get_mute(v) else None)
        finally:
            for _, done in requests:
                done.set()

    def _apply_once(self):
        with self._lock:
            want_mute = self._want_mute
            restore = self._pending_restore
        if not want_mute and not restore:
            return
        roblox = set(self._roblox_pids())
        with self._lock:
            self._closing &= roblox  # buang PID yang sudah benar-benar tertutup
            closing = set(self._closing)
        roblox -= closing
        if not roblox:
            if not want_mute and restore and not self._marker.exists():
                self._pending_restore = False
            return

        muted_now: Set[int] = set()
        exempt_audible: Set[int] = set()
        handled_restore = [False]

        def visit(pid: int, volume):
            if pid not in roblox:
                return
            muted = get_mute(volume)
            if want_mute:
                if self._is_exempt(pid):
                    # Akun Utama tetap bersuara. Windows mengingat status bisu per aplikasi, jadi
                    # sesi baru Akun Utama bisa ikut lahir bisu: selalu dibunyikan lagi.
                    if muted:
                        set_mute(volume, False)
                    exempt_audible.add(pid)
                else:
                    if not muted:
                        set_mute(volume, True)
                    muted_now.add(pid)
            else:
                # Bisukan dimatikan / RbxDeck ditutup: semua Roblox bersuara lagi
                if muted:
                    set_mute(volume, False)
                handled_restore[0] = True

        for_each_session(visit)
        self.muted_pids = muted_now
        self.audible_exempt = exempt_audible

        if not want_mute and restore and handled_restore[0]:
            with self._lock:
                if not self._want_mute:
                    self._pending_restore = False
                    try:
                        self._marker.unlink()
                    except OSError:
                        pass
