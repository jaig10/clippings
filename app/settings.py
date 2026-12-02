import json
import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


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
    ffmpeg_path: Path = Path("D:/tools/ffmpeg/bin/ffmpeg.exe")
    ffprobe_path: Path = Path("D:/tools/ffmpeg/bin/ffprobe.exe")
    yt_dlp_path: Path | None = None
    allowed_extensions: set[Literal["mp4", "mov", "mkv", "webm"]] = Field(
        default_factory=lambda: {"mp4", "mov", "mkv", "webm"}, min_length=1
    )
    probe_timeout_seconds: float = Field(default=30, gt=0, le=300)
    decode_timeout_seconds: float = Field(default=120, gt=0, le=3600)
    decode_threads: int = Field(default=2, ge=1, le=16)
    yt_dlp_timeout_seconds: float = Field(default=900, gt=0, le=7200)
    yt_dlp_socket_timeout_seconds: float = Field(default=30, gt=0, le=120)


class RuntimeSettings(Section):
    max_concurrent_jobs: Literal[1] = 1
    max_concurrent_engines: Literal[1] = 1
    poll_seconds: float = Field(default=1, gt=0, le=30)
    runner_heartbeat_seconds: float = Field(default=5, gt=0, le=30)
    runner_lease_seconds: float = Field(default=30, gt=0, le=300)
    graceful_shutdown_seconds: float = Field(default=15, gt=0, le=60)
    cancellation_poll_seconds: float = Field(default=1, gt=0, le=2)
    cancellation_grace_seconds: float = Field(default=15, gt=0, le=60)
    resume_reconciliation_grace_seconds: float = Field(default=30, gt=0, le=300)
    fixture_enabled: bool = False
    fixture_realtime: bool = True
    fixture_timeout_seconds: float = Field(default=120, gt=0, le=3600)

    @model_validator(mode="after")
    def check_lease(self):
        if self.runner_heartbeat_seconds >= self.runner_lease_seconds:
            raise ValueError("Runner heartbeat interval must be shorter than its lease.")
        return self


class Settings(Section):
    app: AppSettings = Field(default_factory=AppSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    uploads: UploadSettings = Field(default_factory=UploadSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    runtime: RuntimeSettings = Field(default_factory=RuntimeSettings)


def load_settings() -> Settings:
    config = os.environ.get("CLIPPINGS_CONFIG")
    values = yaml.safe_load(Path(config).read_text(encoding="utf-8-sig")) if config else {}
    if not isinstance(values, dict):
        raise ValueError("Settings file must contain a YAML mapping.")
    overrides = {
        "CLIPPINGS_DATA_DIR": ("app", "data_dir", str),
        "CLIPPINGS_PORT": ("app", "port", int),
        "CLIPPINGS_FFPROBE_PATH": ("media", "ffprobe_path", str),
        "CLIPPINGS_FFMPEG_PATH": ("media", "ffmpeg_path", str),
        "CLIPPINGS_YT_DLP_PATH": ("media", "yt_dlp_path", str),
        "CLIPPINGS_YT_DLP_TIMEOUT_SECONDS": ("media", "yt_dlp_timeout_seconds", float),
        "CLIPPINGS_FIXTURE_ENABLED": ("runtime", "fixture_enabled", str),
        "CLIPPINGS_IMPORT_ROOTS": ("storage", "allowed_import_roots", json.loads),
    }
    for name, (section, key, parse) in overrides.items():
        if name in os.environ:
            values.setdefault(section, {})[key] = parse(os.environ[name])
    return Settings.model_validate(values)
