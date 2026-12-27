"""Low-level, version-checked ctypes binding for the Origamo C ABI."""
from __future__ import annotations
import ctypes as ct
import os
import sys
from pathlib import Path

ABI_VERSION = 4

RESET_DTYPE = __import__("numpy").dtype([
    ("level", "<u4"), ("seed", "<u4"), ("difficulty", "u1"),
    ("reserved", "u1", (3,)), ("max_ticks", "<u8")], align=False)
ACTION_DTYPE = __import__("numpy").dtype(("<i4", (3,)))
INSTANCE_DTYPE = __import__("numpy").dtype([
    ("instance_id", "<u4"), ("level", "<u4"),
    ("target_offset", "<u4"), ("target_count", "<u4"),
    ("piece_offset", "<u4"), ("piece_count", "<u4"),
    ("selected_active", "u1"), ("selected_type", "u1"),
    ("selected_orientation", "u1"), ("status", "u1"), ("difficulty", "u1"),
    ("reserved", "u1", (3,)),
    ("selected_width", "<u2"), ("selected_height", "<u2"),
    ("dump_count", "<u4"), ("ticks", "<u8")], align=False)
TARGET_DTYPE = __import__("numpy").dtype([
    ("object_id", "<u4"), ("kind", "<u2"), ("group", "<u2"), ("x", "<i4"), ("y", "<i4"),
    ("state", "<u2"), ("variant", "<u2")], align=False)
PIECE_DTYPE = __import__("numpy").dtype([
    ("object_id", "<u4"), ("type", "<u4"), ("orientation", "<u4"), ("x", "<i4"), ("y", "<i4"),
    ("area", "u1"), ("reserved", "u1", (3,))], align=False)
SEMANTIC_ACTION_DTYPE = __import__("numpy").dtype([
    ("kind", "<u4"), ("object_id", "<u4"), ("parameter", "<u4")], align=False)
SEMANTIC_RESULT_DTYPE = __import__("numpy").dtype([
    ("outcome", "u1"), ("status", "u1"), ("reserved", "u1", (2,)), ("ticks", "<u8")], align=False)
RESULT_DTYPE = __import__("numpy").dtype([
    ("instance_id", "<u4"), ("level", "<u4"), ("seed", "<u4"),
    ("difficulty", "u1"), ("status", "u1"), ("terminal_reason", "u1"),
    ("success", "u1"), ("completion_ticks_valid", "u1"),
    ("reserved", "u1", (3,)), ("ticks_executed", "<u8"),
    ("completion_ticks", "<u8")], align=False)
GENERATED_INFO_DTYPE = __import__("numpy").dtype([
    ("seed", "<u4"), ("fill_percent", "<u4"), ("groups", "<u4"), ("cell_count", "<u4"),
    ("name", "S48"), ("background", "S24"), ("music", "S24"),
    ("score", "<i4"), ("belt", "<i4"), ("speed", "<i4"), ("spacing", "<i4")], align=False)
GENERATED_CELL_DTYPE = __import__("numpy").dtype([
    ("group", "<u2"), ("variant", "<u2"), ("x", "<i4"), ("y", "<i4")], align=False)

_EXPECTED_SIZES = {"reset": 20, "action": 12, "instance": 48, "target": 20, "piece": 24, "semantic_action": 12, "semantic_result": 12, "result": 36, "generated_info": 128, "generated_cell": 12}
for _name, _dtype in (("reset", RESET_DTYPE), ("action", ACTION_DTYPE), ("instance", INSTANCE_DTYPE),
                      ("target", TARGET_DTYPE), ("piece", PIECE_DTYPE), ("semantic_action", SEMANTIC_ACTION_DTYPE),
                      ("semantic_result", SEMANTIC_RESULT_DTYPE), ("result", RESULT_DTYPE),
                      ("generated_info", GENERATED_INFO_DTYPE), ("generated_cell", GENERATED_CELL_DTYPE)):
    if _dtype.itemsize != _EXPECTED_SIZES[_name]:
        raise RuntimeError(f"Origamo {_name} dtype layout mismatch: {_dtype.itemsize}")


def default_library_path() -> Path:
    override = os.environ.get("ORIGAMO_SIM_NATIVE")
    if override:
        path = Path(override).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"ORIGAMO_SIM_NATIVE does not name a file: {path}")
        return path
    root = Path(__file__).resolve().parents[3]
    name = "origamo_sim_native.dll" if sys.platform == "win32" else "liborigamo_sim_native.so"
    path = root / "cpp" / "simulator" / name
    if not path.is_file():
        raise FileNotFoundError(f"Origamo native library not found at {path}; run `make -C cpp/simulator native`")
    return path


_MINGW_RUNTIME_DLLS = ("libgcc_s_seh-1.dll", "libwinpthread-1.dll", "libstdc++-6.dll")


def _mingw_runtime_directory() -> Path | None:
    """Locate the MinGW runtime DLL directory; Python 3.8+ excludes PATH for DLL loading."""
    override = os.environ.get("ORIGAMO_MINGW_BIN")
    if override:
        directory = Path(override.strip().strip('"')).expanduser()
        if not directory.is_dir():
            raise FileNotFoundError(f"ORIGAMO_MINGW_BIN is not a directory: {directory}")
        return directory.resolve()

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry.strip():
            continue
        directory = Path(entry.strip().strip('"')).expanduser()
        if directory.is_dir() and all((directory / name).is_file() for name in _MINGW_RUNTIME_DLLS):
            return directory.resolve()
    return None


class NativeLibrary:
    def __init__(self, path: str | os.PathLike[str] | None = None):
        self.path = Path(path).expanduser().resolve() if path else default_library_path()
        if not self.path.is_file():
            raise FileNotFoundError(f"Origamo native library not found: {self.path}")
        self._dll_directory_handle = None
        if sys.platform == "win32":
            runtime_dir = _mingw_runtime_directory()
            if runtime_dir is not None:
                # Keep this handle alive while the native library is in use.
                self._dll_directory_handle = os.add_dll_directory(str(runtime_dir))
        try:
            self.lib = ct.CDLL(str(self.path))  # CDLL releases the GIL around calls.
        except OSError as exc:
            if self._dll_directory_handle is not None:
                self._dll_directory_handle.close()
                self._dll_directory_handle = None
            if sys.platform == "win32":
                raise OSError(
                    f"Cannot load {self.path} or a dependency. Add your MSYS2/MinGW "
                    f"runtime bin directory to PATH or set ORIGAMO_MINGW_BIN. "
                    f"Original error: {exc}"
                ) from exc
            raise
        self._declare()
        version = self.lib.origamo_sim_abi_version()
        if version != ABI_VERSION:
            raise RuntimeError(f"Origamo native ABI {version} is incompatible with Python ABI {ABI_VERSION}")

    def _declare(self) -> None:
        l = self.lib
        l.origamo_sim_abi_version.restype = ct.c_uint32
        l.origamo_sim_last_error.restype = ct.c_char_p
        vp, u32, i32 = ct.c_void_p, ct.c_uint32, ct.c_int32
        signatures = {
            "origamo_generate_level": ([u32, u32, u32, vp, vp, u32, ct.POINTER(u32)], i32),
            "origamo_resources_create": ([ct.c_char_p, ct.POINTER(vp)], i32),
            "origamo_resources_create_generated": ([ct.c_char_p, u32, u32, u32, ct.POINTER(vp)], i32),
            "origamo_resources_level_count": ([vp, ct.POINTER(u32)], i32),
            "origamo_resources_destroy": ([vp], i32),
            "origamo_batch_create": ([vp, u32, u32, ct.POINTER(vp)], i32),
            "origamo_batch_destroy": ([vp], i32),
            "origamo_batch_instance_count": ([vp, ct.POINTER(u32)], i32),
            "origamo_batch_worker_count": ([vp, ct.POINTER(u32)], i32),
            "origamo_batch_reset": ([vp, vp, u32], i32),
            "origamo_batch_reset_selected": ([vp, vp, vp, u32], i32),
            "origamo_batch_step": ([vp, vp, u32], i32),
            "origamo_batch_act": ([vp, vp, u32], i32),
            "origamo_batch_advance": ([vp, u32], i32),
            "origamo_batch_semantic_step": ([vp, vp, vp, u32], i32),
            "origamo_batch_semantic_step_selected": ([vp, vp, vp, vp, u32], i32),
            "origamo_batch_observe": ([vp, vp, u32, vp, u32, vp, u32,
                                        ct.POINTER(u32), ct.POINTER(u32), ct.POINTER(u32)], i32),
            "origamo_batch_results": ([vp, vp, u32], i32),
        }
        for name, (args, result) in signatures.items():
            fn = getattr(l, name); fn.argtypes = args; fn.restype = result

    def check(self, code: int, *, capacity_ok: bool = False) -> int:
        if code == 0 or (capacity_ok and code == 2):
            return code
        message = self.lib.origamo_sim_last_error()
        raise RuntimeError(message.decode("utf-8", "replace") if message else f"native error {code}")
