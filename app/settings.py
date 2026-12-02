import json
import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppSettings(Section):
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(default=8080, ge=1, le=65535)
    data_dir: Path = Path("D:/youtube-clippings/data")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class StorageSettings(Section):
    allowed_import_roots: list[Path] = Field(default_factory=list)
    minimum_free_space_gib: float = Field(default=10, ge=0, allow_inf_nan=False)
    replace_retry_attempts: int = Field(default=5, ge=1, le=20)
    replace_retry_delay_ms: int = Field(default=150, ge=0, le=2000)


class UploadSettings(Section):
    max_upload_bytes: int = Field(default=21474836480, gt=0)
    stream_to_data_tmp: Literal[True] = True
    spool_directory: Path | None = None


class MediaSettings(Section):
    ffprobe_path: Path = Path("D:/tools/ffmpeg/bin/ffprobe.exe")
    allowed_extensions: set[Literal["mp4", "mov", "mkv", "webm"]] = Field(
        default_factory=lambda: {"mp4", "mov", "mkv", "webm"}, min_length=1
    )
    probe_timeout_seconds: float = Field(default=30, gt=0, le=300)


class Settings(Section):
    app: AppSettings = Field(default_factory=AppSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    uploads: UploadSettings = Field(default_factory=UploadSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)


def load_settings() -> Settings:
    config = os.environ.get("CLIPPINGS_CONFIG")
    values = yaml.safe_load(Path(config).read_text(encoding="utf-8-sig")) if config else {}
    if not isinstance(values, dict):
        raise ValueError("Settings file must contain a YAML mapping.")
    overrides = {
        "CLIPPINGS_DATA_DIR": ("app", "data_dir", str),
        "CLIPPINGS_PORT": ("app", "port", int),
        "CLIPPINGS_FFPROBE_PATH": ("media", "ffprobe_path", str),
        "CLIPPINGS_IMPORT_ROOTS": ("storage", "allowed_import_roots", json.loads),
    }
    for name, (section, key, parse) in overrides.items():
        if name in os.environ:
            values.setdefault(section, {})[key] = parse(os.environ[name])
    return Settings.model_validate(values)
