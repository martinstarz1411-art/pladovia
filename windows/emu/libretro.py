"""Small, robust libretro front end (ctypes).

Loads a libretro core library, provides all required callbacks and wraps game
loading, frame execution, save states, battery saves, cheats and core options.
"""
from __future__ import annotations

import ctypes as C
import os

import numpy as np

from .i18n import language, t

# ---------------------------------------------------------------- constants
RETRO_DEVICE_JOYPAD = 1
RETRO_DEVICE_MOUSE = 2
RETRO_DEVICE_POINTER = 6
RETRO_DEVICE_ID_JOYPAD_MASK = 256

JOY = {  # libretro joypad ids
    "B": 0, "Y": 1, "SELECT": 2, "START": 3, "UP": 4, "DOWN": 5, "LEFT": 6,
    "RIGHT": 7, "A": 8, "X": 9, "L": 10, "R": 11, "L2": 12, "R2": 13,
    "L3": 14, "R3": 15,
}

PIXFMT_0RGB1555, PIXFMT_XRGB8888, PIXFMT_RGB565 = 0, 1, 2
RETRO_MEMORY_SAVE_RAM = 0
RETRO_MEMORY_RTC = 1
RETRO_LANGUAGES = {"en": 0, "de": 4}
EXPERIMENTAL = 0x10000


# ---------------------------------------------------------------- structures
class retro_system_info(C.Structure):
    _fields_ = [("library_name", C.c_char_p), ("library_version", C.c_char_p),
                ("valid_extensions", C.c_char_p), ("need_fullpath", C.c_bool),
                ("block_extract", C.c_bool)]


class retro_game_geometry(C.Structure):
    _fields_ = [("base_width", C.c_uint), ("base_height", C.c_uint),
                ("max_width", C.c_uint), ("max_height", C.c_uint),
                ("aspect_ratio", C.c_float)]


class retro_system_timing(C.Structure):
    _fields_ = [("fps", C.c_double), ("sample_rate", C.c_double)]


class retro_system_av_info(C.Structure):
    _fields_ = [("geometry", retro_game_geometry), ("timing", retro_system_timing)]


class retro_game_info(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t),
                ("meta", C.c_char_p)]


class retro_variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


class retro_message(C.Structure):
    _fields_ = [("msg", C.c_char_p), ("frames", C.c_uint)]


class retro_message_ext(C.Structure):
    _fields_ = [("msg", C.c_char_p), ("duration", C.c_uint), ("priority", C.c_uint),
                ("level", C.c_int), ("target", C.c_int), ("type", C.c_int),
                ("progress", C.c_int8)]


class retro_memory_descriptor(C.Structure):
    _fields_ = [("flags", C.c_uint64), ("ptr", C.c_void_p), ("offset", C.c_size_t),
                ("start", C.c_size_t), ("select", C.c_size_t), ("disconnect", C.c_size_t),
                ("len", C.c_size_t), ("addrspace", C.c_char_p)]


class retro_memory_map(C.Structure):
    _fields_ = [("descriptors", C.POINTER(retro_memory_descriptor)), ("num_descriptors", C.c_uint)]


ENV_CB = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO_CB = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO_CB = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
AUDIO_BATCH_CB = C.CFUNCTYPE(C.c_size_t, C.POINTER(C.c_int16), C.c_size_t)
POLL_CB = C.CFUNCTYPE(None)
STATE_CB = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
LOG_CB = C.CFUNCTYPE(None, C.c_int, C.c_char_p)


class retro_log_callback(C.Structure):
    _fields_ = [("log", LOG_CB)]


class CoreError(RuntimeError):
    pass


def _make_lut(fmt):
    """Lookup table 16-bit pixel -> B,G,R,X (65536 x 4 bytes)."""
    v = np.arange(65536, dtype=np.uint32)
    if fmt == PIXFMT_RGB565:
        r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
        g8 = (g << 2) | (g >> 4)
    else:
        r, g, b = (v >> 10) & 31, (v >> 5) & 31, v & 31
        g8 = (g << 3) | (g >> 2)
    out = np.empty((65536, 4), np.uint8)
    out[:, 0] = (b << 3) | (b >> 2)
    out[:, 1] = g8
    out[:, 2] = (r << 3) | (r >> 2)
    out[:, 3] = 255
    return out


_LUT565 = _make_lut(PIXFMT_RGB565)
_LUT1555 = _make_lut(PIXFMT_0RGB1555)


def frame_rgb(frame):
    """B,G,R,X picture -> contiguous RGB array."""
    return np.ascontiguousarray(frame[:, :, 2::-1])


class retro_input_descriptor(C.Structure):
    _fields_ = [("port", C.c_uint), ("device", C.c_uint), ("index", C.c_uint),
                ("id", C.c_uint), ("description", C.c_char_p)]


class CoreOption:
    """One core option (from SET_VARIABLES)."""

    def __init__(self, key: str, desc: str, values: list[str]):
        self.key, self.desc, self.values = key, desc, values
        self.default = values[0] if values else ""


class Core:
    """One loaded libretro core library with at most one game."""

    def __init__(self, dll_path: str, system_dir: str, save_dir: str,
                 option_overrides: dict[str, str] | None = None, log=None):
        self.dll_path = os.path.abspath(dll_path)
        self.system_dir = os.path.abspath(system_dir).encode("utf-8")
        self.save_dir = os.path.abspath(save_dir).encode("utf-8")
        self.log = log or (lambda *a: None)
        self.options: dict[str, CoreOption] = {}
        self.option_values: dict[str, str] = dict(option_overrides or {})
        self._opt_bufs: dict[str, bytes] = {}
        self._old_bufs: list[bytes] = []
        self.options_dirty = False
        self.pixfmt = PIXFMT_0RGB1555
        self.av = retro_system_av_info()
        self.geometry_changed = False
        self.messages: list[str] = []
        self.input_descriptors: dict[int, str] = {}
        self.game_loaded = False
        self.mem_maps = []         # (start, len, ptr, select, flags) from SET_MEMORY_MAPS
        self._keep = []  # keeps ctypes objects alive

        # Input/output state (set/read by the front end)
        self.joypad = 0            # bit mask, port 0
        self.pointer = (0, 0, 0)   # x, y (-0x7fff..0x7fff), pressed
        self.frame = None          # last copied picture (np.uint8, H x W x 4, B,G,R,X)
        self.frame_size = (0, 0)
        self.frame_new = False
        self.want_video = True
        self.audio_sink = None     # callable(np.ndarray int16 (n,2))

        if not os.path.isfile(self.dll_path):
            raise CoreError(t("Emulation core not found: {name}", name=os.path.basename(self.dll_path)))
        # directory for dependent libraries
        if hasattr(os, "add_dll_directory"):
            self._dlldir = os.add_dll_directory(os.path.dirname(self.dll_path))
        self.lib = C.CDLL(self.dll_path)
        self._bind()

        if self.lib.retro_api_version() != 1:
            raise CoreError(t("Incompatible emulation core"))

        info = retro_system_info()
        self.lib.retro_get_system_info(C.byref(info))
        self.name = (info.library_name or b"?").decode("utf-8", "replace")
        self.version = (info.library_version or b"").decode("utf-8", "replace")
        self.extensions = (info.valid_extensions or b"").decode().split("|")
        self.need_fullpath = bool(info.need_fullpath)

        self._cb_env = ENV_CB(self._environment)
        self._cb_video = VIDEO_CB(self._video_refresh)
        self._cb_audio = AUDIO_CB(self._audio_sample)
        self._cb_batch = AUDIO_BATCH_CB(self._audio_batch)
        self._cb_poll = POLL_CB(self._input_poll)
        self._cb_state = STATE_CB(self._input_state)
        self._cb_log = LOG_CB(self._log_cb)
        self._log_struct = retro_log_callback(self._cb_log)
        self._single_samples: list[int] = []

        self.lib.retro_set_environment(self._cb_env)
        self.lib.retro_init()
        self.lib.retro_set_video_refresh(self._cb_video)
        self.lib.retro_set_audio_sample(self._cb_audio)
        self.lib.retro_set_audio_sample_batch(self._cb_batch)
        self.lib.retro_set_input_poll(self._cb_poll)
        self.lib.retro_set_input_state(self._cb_state)
        self.initialized = True

    # ------------------------------------------------------------ Bindings
    def _bind(self):
        L = self.lib
        sig = {
            "retro_api_version": (C.c_uint, []),
            "retro_init": (None, []), "retro_deinit": (None, []),
            "retro_get_system_info": (None, [C.c_void_p]),
            "retro_get_system_av_info": (None, [C.c_void_p]),
            "retro_set_environment": (None, [ENV_CB]),
            "retro_set_video_refresh": (None, [VIDEO_CB]),
            "retro_set_audio_sample": (None, [AUDIO_CB]),
            "retro_set_audio_sample_batch": (None, [AUDIO_BATCH_CB]),
            "retro_set_input_poll": (None, [POLL_CB]),
            "retro_set_input_state": (None, [STATE_CB]),
            "retro_set_controller_port_device": (None, [C.c_uint, C.c_uint]),
            "retro_reset": (None, []), "retro_run": (None, []),
            "retro_serialize_size": (C.c_size_t, []),
            "retro_serialize": (C.c_bool, [C.c_void_p, C.c_size_t]),
            "retro_unserialize": (C.c_bool, [C.c_void_p, C.c_size_t]),
            "retro_cheat_reset": (None, []),
            "retro_cheat_set": (None, [C.c_uint, C.c_bool, C.c_char_p]),
            "retro_load_game": (C.c_bool, [C.c_void_p]),
            "retro_unload_game": (None, []),
            "retro_get_memory_data": (C.c_void_p, [C.c_uint]),
            "retro_get_memory_size": (C.c_size_t, [C.c_uint]),
        }
        for name, (res, args) in sig.items():
            f = getattr(L, name)
            f.restype = res
            f.argtypes = args

    # ------------------------------------------------------------ Callbacks
    def _log_cb(self, level, fmt):
        try:
            if level >= 2:  # warnings/errors only
                self.log(f"[{self.name}] {(fmt or b'').decode('utf-8', 'replace').strip()}")
        except Exception:
            pass

    def _environment(self, cmd, data):
        try:
            return self._env(cmd & 0xFFFF, data)
        except Exception as exc:  # never propagate into the core
            self.log(f"env {cmd} error: {exc}")
            return False

    def _env(self, cmd, data):
        if cmd == 1:      # SET_ROTATION
            return False
        if cmd == 3:      # GET_CAN_DUPE
            C.cast(data, C.POINTER(C.c_bool))[0] = True
            return True
        if cmd == 6:      # SET_MESSAGE
            m = C.cast(data, C.POINTER(retro_message))[0]
            if m.msg:
                self.messages.append(m.msg.decode("utf-8", "replace"))
            return True
        if cmd == 60:     # SET_MESSAGE_EXT
            m = C.cast(data, C.POINTER(retro_message_ext))[0]
            if m.msg and m.target != 2:  # 2 = log only
                self.messages.append(m.msg.decode("utf-8", "replace"))
            return True
        if cmd == 62:     # GET_MESSAGE_INTERFACE_VERSION
            if data:
                C.cast(data, C.POINTER(C.c_uint))[0] = 1
            return True
        if cmd == 8:      # SET_PERFORMANCE_LEVEL
            return True
        if cmd == 9:      # GET_SYSTEM_DIRECTORY
            C.cast(data, C.POINTER(C.c_char_p))[0] = self.system_dir
            return True
        if cmd == 31:     # GET_SAVE_DIRECTORY
            C.cast(data, C.POINTER(C.c_char_p))[0] = self.save_dir
            return True
        if cmd == 30:     # GET_CORE_ASSETS_DIRECTORY
            C.cast(data, C.POINTER(C.c_char_p))[0] = self.system_dir
            return True
        if cmd == 10:     # SET_PIXEL_FORMAT
            fmt = C.cast(data, C.POINTER(C.c_int))[0]
            if fmt in (0, 1, 2):
                self.pixfmt = fmt
                return True
            return False
        if cmd == 11:     # SET_INPUT_DESCRIPTORS (kept for diagnostics)
            arr = C.cast(data, C.POINTER(retro_input_descriptor))
            self.input_descriptors = {}
            i = 0
            while arr[i].description and i < 256:
                d = arr[i]
                if d.port == 0 and d.device == RETRO_DEVICE_JOYPAD:
                    self.input_descriptors[d.id] = d.description.decode("utf-8", "replace")
                i += 1
            return True
        if cmd == 36:     # SET_MEMORY_MAPS (bus addresses for memory access)
            mm = C.cast(data, C.POINTER(retro_memory_map))[0]
            self.mem_maps = []
            for i in range(min(mm.num_descriptors, 256)):
                d = mm.descriptors[i]
                if d.ptr and d.len:
                    self.mem_maps.append((d.start, d.len, d.ptr + d.offset, d.select, d.flags))
            return True
        if cmd in (35, 44, 64, 66, 78):  # controller info, quirks ...
            return True
        if cmd == 13:     # SET_HW_RENDER -> software rendering only
            return False
        if cmd == 15:     # GET_VARIABLE
            var = C.cast(data, C.POINTER(retro_variable))[0]
            key = (var.key or b"").decode()
            val = self.get_option(key)
            if val is None:
                return False
            buf = self._opt_bufs.get(key)
            if buf is None or buf != val.encode():
                buf = val.encode()
                self._opt_bufs[key] = buf
                self._old_bufs.append(buf)  # never free old pointers
            # c_char_p points to the bytes buffer kept in _opt_bufs
            var_ptr = C.cast(data, C.POINTER(retro_variable))
            var_ptr[0].value = buf
            return True
        if cmd == 16:     # SET_VARIABLES
            arr = C.cast(data, C.POINTER(retro_variable))
            i = 0
            while arr[i].key:
                key = arr[i].key.decode()
                raw = (arr[i].value or b"").decode("utf-8", "replace")
                desc, _, vals = raw.partition(";")
                values = [v for v in vals.strip().split("|") if v != ""]
                self.options[key] = CoreOption(key, desc.strip(), values)
                i += 1
            return True
        if cmd == 17:     # GET_VARIABLE_UPDATE
            C.cast(data, C.POINTER(C.c_bool))[0] = self.options_dirty
            self.options_dirty = False
            return True
        if cmd == 52:     # GET_CORE_OPTIONS_VERSION -> 0 = Legacy SET_VARIABLES
            C.cast(data, C.POINTER(C.c_uint))[0] = 0
            return True
        if cmd == 18:     # SET_SUPPORT_NO_GAME
            return True
        if cmd == 19:     # GET_LIBRETRO_PATH
            self._libpath = self.dll_path.encode()
            C.cast(data, C.POINTER(C.c_char_p))[0] = self._libpath
            return True
        if cmd == 27:     # GET_LOG_INTERFACE
            C.cast(data, C.POINTER(retro_log_callback))[0] = self._log_struct
            return True
        if cmd == 32:     # SET_SYSTEM_AV_INFO
            self.av = retro_system_av_info.from_buffer_copy(
                C.string_at(data, C.sizeof(retro_system_av_info)))
            self.geometry_changed = True
            return True
        if cmd == 37:     # SET_GEOMETRY
            g = C.cast(data, C.POINTER(retro_game_geometry))[0]
            self.av.geometry.base_width = g.base_width
            self.av.geometry.base_height = g.base_height
            self.av.geometry.aspect_ratio = g.aspect_ratio
            self.geometry_changed = True
            return True
        if cmd == 38:     # GET_USERNAME
            self._user = b"Player"
            C.cast(data, C.POINTER(C.c_char_p))[0] = self._user
            return True
        if cmd == 39:     # GET_LANGUAGE
            C.cast(data, C.POINTER(C.c_uint))[0] = RETRO_LANGUAGES.get(language(), 0)
            return True
        if cmd == 47:     # GET_AUDIO_VIDEO_ENABLE
            C.cast(data, C.POINTER(C.c_int))[0] = 3
            return True
        if cmd == 51:     # GET_INPUT_BITMASKS
            return True
        if cmd == 70:     # SET_VARIABLE
            if data:
                var = C.cast(data, C.POINTER(retro_variable))[0]
                if var.key and var.value:
                    self.option_values[var.key.decode()] = var.value.decode()
                    self.options_dirty = True
            return True
        if cmd == 55:     # SET_CORE_OPTIONS_DISPLAY
            return True
        return False

    def _video_refresh(self, data, width, height, pitch):
        if not data or not self.want_video:
            return
        try:
            if self.pixfmt == PIXFMT_XRGB8888:
                bpp = 4
            else:
                bpp = 2
            raw = np.ctypeslib.as_array(C.cast(data, C.POINTER(C.c_uint8)),
                                        shape=(height * pitch,))
            rows = raw.reshape(height, pitch)[:, :width * bpp]
            # always deliver B,G,R,X (matches the ARGB8888 GPU texture)
            if bpp == 4:
                self.frame = rows.reshape(height, width, 4).copy()
            else:
                v = rows.copy().view("<u2").reshape(height, width)
                lut = _LUT565 if self.pixfmt == PIXFMT_RGB565 else _LUT1555
                self.frame = lut[v]
            self.frame_size = (width, height)
            self.frame_new = True
        except Exception as exc:
            self.log(f"video error: {exc}")

    def _audio_sample(self, left, right):
        self._single_samples.append(left)
        self._single_samples.append(right)

    def _audio_batch(self, data, frames):
        if self.audio_sink is not None and frames:
            arr = np.ctypeslib.as_array(data, shape=(frames * 2,)).copy()
            self.audio_sink(arr.reshape(frames, 2))
        return frames

    def _input_poll(self):
        pass

    def _input_state(self, port, device, index, id_):
        if port != 0:
            return 0
        device &= 0xFF
        if device == RETRO_DEVICE_JOYPAD:
            if id_ == RETRO_DEVICE_ID_JOYPAD_MASK:
                return self.joypad & 0x7FFF
            return 1 if (self.joypad >> id_) & 1 else 0
        if device == RETRO_DEVICE_POINTER and index == 0:
            x, y, p = self.pointer
            if id_ == 0:
                return x
            if id_ == 1:
                return y
            if id_ == 2:
                return p
            if id_ == 3:  # COUNT
                return 1 if p else 0
        return 0

    # ------------------------------------------------------------ options
    def get_option(self, key):
        if key in self.option_values:
            val = self.option_values[key]
            opt = self.options.get(key)
            if opt is None or not opt.values or val in opt.values:
                return val
        opt = self.options.get(key)
        return opt.default if opt else None

    def set_option(self, key, value):
        self.option_values[key] = value
        self.options_dirty = True

    # ------------------------------------------------------------ game
    def load_game(self, path: str):
        path = os.path.abspath(path)
        p = path.encode("utf-8")
        gi = retro_game_info()
        gi.path = p
        self._keep = [p]
        if self.need_fullpath:
            gi.data, gi.size = None, 0
        else:
            with open(path, "rb") as fh:
                blob = fh.read()
            buf = C.create_string_buffer(blob, len(blob))
            self._keep.append(buf)
            gi.data = C.cast(buf, C.c_void_p)
            gi.size = len(blob)
        if not self.lib.retro_load_game(C.byref(gi)):
            raise CoreError(t("The core could not load this game."))
        self.game_loaded = True
        self.lib.retro_get_system_av_info(C.byref(self.av))
        self.lib.retro_set_controller_port_device(0, RETRO_DEVICE_JOYPAD)

    @property
    def fps(self):
        f = self.av.timing.fps
        return f if 1 < f < 500 else 60.0

    @property
    def sample_rate(self):
        r = self.av.timing.sample_rate
        return r if 1000 < r < 400000 else 44100.0

    @property
    def aspect(self):
        g = self.av.geometry
        if g.aspect_ratio > 0:
            return g.aspect_ratio
        return g.base_width / max(1, g.base_height)

    def run(self):
        self.lib.retro_run()
        if self._single_samples and self.audio_sink is not None:
            arr = np.array(self._single_samples, np.int16).reshape(-1, 2)
            self._single_samples.clear()
            self.audio_sink(arr)
        else:
            self._single_samples.clear()

    def reset(self):
        self.lib.retro_reset()

    # ------------------------------------------------------------ States
    def serialize(self) -> bytes | None:
        n = self.lib.retro_serialize_size()
        if not n:
            return None
        buf = C.create_string_buffer(n)
        if not self.lib.retro_serialize(buf, n):
            return None
        return buf.raw

    def unserialize(self, blob: bytes) -> bool:
        buf = C.create_string_buffer(blob, len(blob))
        return bool(self.lib.retro_unserialize(buf, len(blob)))

    # ------------------------------------------------------------ SRAM
    def memory(self, mem_id=RETRO_MEMORY_SAVE_RAM):
        size = self.lib.retro_get_memory_size(mem_id)
        ptr = self.lib.retro_get_memory_data(mem_id)
        if not size or not ptr:
            return None
        return (C.c_uint8 * size).from_address(ptr)

    def bus_ptr(self, addr: int, n: int = 1):
        """Pointer to a bus address (e.g. GBA 0x02000000, GB 0xD000) through the memory maps of the core."""
        for start, ln, ptr, _sel, _fl in self.mem_maps:
            if start <= addr and addr + n <= start + ln:
                return ptr + (addr - start)
        return None

    def read_sram(self) -> bytes | None:
        m = self.memory()
        return bytes(m) if m is not None else None

    def write_sram(self, blob: bytes) -> bool:
        m = self.memory()
        if m is None:
            return False
        n = min(len(m), len(blob))
        C.memmove(m, blob, n)
        return True

    # ------------------------------------------------------------ Cheats
    def set_cheats(self, cheats):
        self.lib.retro_cheat_reset()
        idx = 0
        for ch in cheats:
            if ch.get("enabled"):
                code = ch.get("code", "").strip().replace("\n", "+")
                if code:
                    self.lib.retro_cheat_set(idx, True, code.encode())
                    idx += 1

    # ------------------------------------------------------------ end
    def close(self):
        try:
            if self.game_loaded:
                self.lib.retro_unload_game()
                self.game_loaded = False
            if self.initialized:
                self.lib.retro_deinit()
                self.initialized = False
        finally:
            self.audio_sink = None
