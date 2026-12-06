import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _default_data_dir() -> Path:
    if os.name == "nt":
        return Path("D:/youtube-clippings/data")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "YouTube Clippings"
    data_home = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data_home.is_absolute():
        data_home = Path.home() / ".local" / "share"
    return data_home / "youtube-clippings"


def _default_media_tool(name: str) -> Path:
    if os.name == "nt":
        return Path("D:/tools/ffmpeg/bin") / f"{name}.exe"
    found = shutil.which(name)
    return Path(found).absolute() if found else Path("/usr/bin") / name


class AppSettings(Section):
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(default=8080, ge=1, le=65535)
    data_dir: Path = Field(default_factory=_default_data_dir)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class StorageSettings(Section):
    allowed_import_roots: list[Path] = Field(default_factory=list)
    minimum_free_space_gib: float = Field(default=10, ge=0, allow_inf_nan=False)
    minimum_system_free_bytes: int = Field(default=2 * 1024**3, ge=0)
    minimum_available_memory_bytes: int = Field(default=1024**3, ge=0)
    replace_retry_attempts: int = Field(default=5, ge=1, le=20)
    replace_retry_delay_ms: int = Field(default=150, ge=0, le=2000)


class UploadSettings(Section):
    max_upload_bytes: int = Field(default=21474836480, gt=0)
    stream_to_data_tmp: Literal[True] = True
    spool_directory: Path | None = None


class MediaSettings(Section):
    ffmpeg_path: Path = Field(default_factory=lambda: _default_media_tool("ffmpeg"))
    ffprobe_path: Path = Field(default_factory=lambda: _default_media_tool("ffprobe"))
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


def candidate_config_path(checkout: Path | None, explicit: Path | None = None) -> Path:
    if checkout is None or not checkout.is_absolute():
        raise ValueError("Clips Kitty candidate selection requires a separate absolute checkout path.")
    try:
        expected = checkout.resolve() / "config" / "settings.yaml"
        if expected.resolve() == expected and (explicit is None or explicit.resolve() == expected):
            return expected
    except (RuntimeError, OSError) as exc:
        raise ValueError("Could not resolve the Clips Kitty candidate checkout config.") from exc
    raise ValueError("Clips Kitty candidate selection requires config/settings.yaml in its derived checkout.")


class ClipsKittySettings(Section):
    enabled: bool = False
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)
    repo_dir: Path | None = None
    candidate_id_selection: bool = False
    candidate_id_repo_dir: Path | None = None
    python_path: Path | None = None
    config_path: Path | None = None
    expected_commit: str = "8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672"
    verify_commit: bool = True
    manage_service: bool = True
    allow_external_service: bool = False
    ollama_host: str = "http://127.0.0.1:11434"
    yolo_config_dir: Path | None = None
    hf_home: Path | None = None
    manage_model_server: bool = False
    allow_external_model_server: bool = False
    llama_server_path: Path | None = None
    llama_model_path: Path | None = None
    llama_port: int = Field(default=18034, ge=1, le=65535)
    llama_model_alias: str = "phase1-local"
    ollama_bridge_port: int = Field(default=11434, ge=1, le=65535)
    startup_timeout_seconds: float = Field(default=90, gt=0, le=300)
    execution_timeout_seconds: float = Field(default=600, gt=0, le=3600)
    poll_interval_seconds: float = Field(default=1.0, gt=0, le=30)
    max_clips: int = Field(default=3, ge=1, le=20)
    min_score: int = Field(default=0, ge=0, le=100)
    captions: bool = False
    force: bool = True

    @model_validator(mode="after")
    def validate_loopback_and_commit(self):
        parsed = urlsplit(self.ollama_host.strip())
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.port is None:
            raise ValueError("Clips Kitty ollama_host must be a loopback http://127.0.0.1:<port> URL.")
        self.ollama_host = f"http://{parsed.hostname}:{parsed.port}"
        if not re.fullmatch(r"[0-9a-f]{40}", self.expected_commit):
            raise ValueError("Clips Kitty expected_commit must be a 40-character lowercase SHA-1 hash.")
        candidate_checkout = self.candidate_id_repo_dir
        if self.candidate_id_selection:
            if not (
                os.name == "nt" and self.manage_service and self.manage_model_server and self.verify_commit
                and not self.allow_external_service and not self.allow_external_model_server
            ):
                raise ValueError("Clips Kitty candidate selection requires verified, managed Windows services.")
            if (candidate_checkout is None or not candidate_checkout.is_absolute()
                    or (self.repo_dir is not None and candidate_checkout.resolve() == self.repo_dir.resolve())):
                raise ValueError("Clips Kitty candidate selection requires a separate absolute checkout path.")
            candidate_config_path(candidate_checkout, self.config_path)
        elif candidate_checkout is not None:
            raise ValueError("Clips Kitty candidate_id_repo_dir requires candidate_id_selection.")
        return self


class OpenShortsSettings(Section):
    enabled: bool = False
    checkout: Path | None = None
    git_path: Path | None = None
    python_path: Path | None = None
    patch_path: Path | None = None
    llama_server_path: Path | None = None
    llama_model_path: Path | None = None
    yolo_model_path: Path | None = None
    whisper_model_dir: Path | None = None
    external_transcripts: dict[str, Path] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=420, ge=1, le=420)

    @model_validator(mode="after")
    def validate_transcript_keys(self):
        if any(not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in self.external_transcripts):
            raise ValueError("OpenShorts transcript keys must be lowercase source SHA-256 hashes.")
        return self


class EnginesSettings(Section):
    clips_kitty: ClipsKittySettings = Field(default_factory=ClipsKittySettings)
    openshorts: OpenShortsSettings = Field(default_factory=OpenShortsSettings)


class Settings(Section):
    app: AppSettings = Field(default_factory=AppSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    uploads: UploadSettings = Field(default_factory=UploadSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    runtime: RuntimeSettings = Field(default_factory=RuntimeSettings)
    engines: EnginesSettings = Field(default_factory=EnginesSettings)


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
