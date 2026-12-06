from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from app import resources, settings


@pytest.mark.parametrize("platform,xdg,relative", [
    ("darwin", None, "Library/Application Support/YouTube Clippings"),
    ("linux", None, ".local/share/youtube-clippings"),
    ("linux", "config/data", ".local/share/youtube-clippings"),
    ("linux", "absolute", "xdg/youtube-clippings"),
])
def test_posix_data_defaults(monkeypatch, tmp_path, platform, xdg, relative):
    monkeypatch.setattr(settings, "os", SimpleNamespace(
        name="posix",
        environ={} if xdg is None else {"XDG_DATA_HOME": str(tmp_path / "xdg") if xdg == "absolute" else xdg},
    ))
    monkeypatch.setattr(settings, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(settings.Path, "home", lambda: tmp_path)
    assert settings.AppSettings().data_dir == tmp_path / relative


def test_portable_media_defaults_preserve_explicit_config(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(settings.shutil, "which", lambda name: str(tmp_path / name))
    assert settings.MediaSettings().ffmpeg_path == tmp_path / "ffmpeg"
    assert settings.MediaSettings().ffprobe_path == tmp_path / "ffprobe"
    explicit = tmp_path / "pinned-ffmpeg"
    assert settings.MediaSettings(ffmpeg_path=explicit).ffmpeg_path == explicit


def test_windows_defaults_are_preserved(monkeypatch):
    monkeypatch.setattr(settings, "os", SimpleNamespace(name="nt"))
    assert settings.AppSettings().data_dir == Path("D:/youtube-clippings/data")
    assert settings.MediaSettings().ffmpeg_path == Path("D:/tools/ffmpeg/bin/ffmpeg.exe")
    assert settings.MediaSettings().ffprobe_path == Path("D:/tools/ffmpeg/bin/ffprobe.exe")


def test_native_memory_and_system_disk_are_measurable():
    assert resources.available_memory_bytes() > 0
    assert resources.system_free_bytes() > 0


def test_darwin_memory_uses_available_from_psutil(monkeypatch):
    monkeypatch.setattr(resources, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(resources, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setitem(sys.modules, "psutil", SimpleNamespace(
        virtual_memory=lambda: SimpleNamespace(available=123456),
    ))
    assert resources.available_memory_bytes() == 123456
    monkeypatch.setitem(sys.modules, "psutil", None)
    with pytest.raises(OSError, match="macOS"):
        resources.available_memory_bytes()
