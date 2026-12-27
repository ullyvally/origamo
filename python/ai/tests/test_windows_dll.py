"""DLL dependency search tests, using stubs so they also run on Linux."""
import os

import pytest

from origamo_ai import native


def test_find_mingw_runtime_directory_on_path(tmp_path, monkeypatch):
    runtime = tmp_path / "msys2" / "mingw64" / "bin"
    runtime.mkdir(parents=True)
    for name in native._MINGW_RUNTIME_DLLS:
        (runtime / name).touch()
    monkeypatch.delenv("ORIGAMO_MINGW_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "unrelated") + os.pathsep + str(runtime))
    assert native._mingw_runtime_directory() == runtime.resolve()


def test_explicit_mingw_override(tmp_path, monkeypatch):
    runtime = tmp_path / "custom" / "bin"
    runtime.mkdir(parents=True)
    monkeypatch.setenv("ORIGAMO_MINGW_BIN", str(runtime))
    monkeypatch.setenv("PATH", "")
    assert native._mingw_runtime_directory() == runtime.resolve()
    monkeypatch.setenv("ORIGAMO_MINGW_BIN", str(tmp_path / "absent"))
    with pytest.raises(FileNotFoundError, match="ORIGAMO_MINGW_BIN"):
        native._mingw_runtime_directory()


def test_windows_registers_directory_before_load(tmp_path, monkeypatch):
    runtime = tmp_path / "mingw64" / "bin"
    runtime.mkdir(parents=True)
    dll = tmp_path / "origamo_sim_native.dll"
    dll.touch()
    monkeypatch.setenv("ORIGAMO_MINGW_BIN", str(runtime))
    monkeypatch.setattr(native.sys, "platform", "win32")
    events = []

    class Handle:
        def close(self):
            events.append("close")

    handle = Handle()

    def add_dll_directory(path):
        events.append(("add", path))
        return handle

    class FakeDLL:
        @staticmethod
        def origamo_sim_abi_version():
            return native.ABI_VERSION

    def load(path):
        events.append(("load", path))
        return FakeDLL()

    monkeypatch.setattr(native.os, "add_dll_directory", add_dll_directory, raising=False)
    monkeypatch.setattr(native.ct, "CDLL", load)
    monkeypatch.setattr(native.NativeLibrary, "_declare", lambda self: None)

    library = native.NativeLibrary(dll)
    assert events == [("add", str(runtime.resolve())), ("load", str(dll.resolve()))]
    assert library._dll_directory_handle is handle
