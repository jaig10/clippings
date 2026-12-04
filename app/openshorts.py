"""The reviewed native Windows, local MP4 OpenShorts profile."""

from collections.abc import Callable
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time

from .clips import Artifact, assert_not_cancelled, confined_file, digest_file
from .diagnostics import IntakeError
from .intake import local_absolute
from .jobs import json_value
from .processes import CleanupUnconfirmed, ProcessCancelled, start_owned_process

BASE_COMMIT = "28be61e92f478393bf387108ba88b9c491bb66f2"
PORT_COMMIT = "e0da345101a17072de566188f85ecf9b3142af5e"
PORT_TREE = "7ceb511a2aecd8dee9affb6a862c8bb2cbbaec0d"
PATCH_DIGEST = "9925b80c58b3013f64259af677cf915e656137c2abab11539b497f9d6d5deb16"
MODEL_DIGESTS = {
    "llama_model_path": "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    "yolo_model_path": "f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36",
    "whisper_model_bin": "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
}
PROFILE = "windows_cpu_local_mp4"
JSON_LIMIT = 16 * 1024 * 1024
FILE_SETTINGS = ("git_path", "python_path", "patch_path", "llama_server_path", "llama_model_path", "yolo_model_path")


def unavailable(message):
    return IntakeError("UNAVAILABLE", message, 422)


def openshorts_snapshot(config, source):
    if not config.enabled or os.name != "nt":
        raise unavailable("The OpenShorts native Windows CLI is unavailable.")
    if Path(source["stored_path"]).suffix.lower() != ".mp4":
        raise IntakeError("INPUT_REJECTED", "The qualified OpenShorts profile requires a managed MP4.", 422)
    transcript = config.external_transcripts.get(source["sha256"])
    required = ("checkout", *FILE_SETTINGS)
    if any(getattr(config, key) is None for key in required) or (transcript is None and config.whisper_model_dir is None):
        raise unavailable("The OpenShorts runtime or transcript/ASR configuration is incomplete.")
    return {
        **{key: str(getattr(config, key)) for key in required},
        "base_commit": BASE_COMMIT, "port_commit": PORT_COMMIT, "port_tree": PORT_TREE,
        "patch_sha256": PATCH_DIGEST, "profile": PROFILE,
        "timeout_seconds": config.timeout_seconds, "workers": 1,
        "transcript_mode": "external" if transcript is not None else "local_asr",
        "transcript_path": str(transcript) if transcript is not None else None,
        "whisper_model_dir": str(config.whisper_model_dir) if transcript is None else None,
        "model_provider": "private_loopback_llama_cpp",
        "model_sha256": {key: digest for key, digest in MODEL_DIGESTS.items()
                         if key != "whisper_model_bin" or transcript is None},
    }


def local_path(value, name, directory=False):
    path = Path(value)
    if not local_absolute(path) or (not path.is_dir() if directory else not path.is_file()):
        raise unavailable(f"The configured OpenShorts {name} is unavailable.")
    path = path.resolve(strict=True)
    if not local_absolute(path):
        raise unavailable(f"The configured OpenShorts {name} must resolve to a local path.")
    return path


def executable(value, name):
    path = local_path(value, name)
    binary_type = ctypes.c_ulong()
    if path.suffix.lower() != ".exe" or not ctypes.windll.kernel32.GetBinaryTypeW(str(path), ctypes.byref(binary_type)):
        raise unavailable(f"The configured OpenShorts {name} is not a Windows executable.")
    return path


def child_environment(media, checkout, python_path, python_home, llama_server):
    # Environment names on Windows are case-insensitive. Construct this from scratch.
    system = local_path(os.environ["SystemRoot"], "Windows system directory", directory=True)
    system_dirs = (system / "System32", system)
    lookup_dirs = dict.fromkeys((*(path.parent for path in media.values()), *system_dirs))
    lookup = os.pathsep.join(map(str, lookup_dirs))
    for name, configured in media.items():
        if configured.name.lower() != f"{name}.exe":
            raise unavailable(f"OpenShorts requires the configured executable to be named {name}.exe.")
        # Bare Windows subprocess lookup can search its executable directory and cwd ahead of PATH.
        for folder in (checkout, python_path.parent, python_home, llama_server.parent, *system_dirs):
            candidate = folder / configured.name
            if candidate.is_file() and candidate.resolve() != configured:
                raise unavailable(f"An executable shadows configured {name} in the OpenShorts runtime.")
    keep = (
        "SystemRoot", "SystemDrive", "WINDIR", "USERNAME", "USERPROFILE",
        "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "TEMP", "TMP",
    )
    environment = {
        **{name: os.environ[name] for name in keep if name in os.environ},
        "PATH": lookup, "PATHEXT": ".EXE", "NoDefaultCurrentDirectoryInExePath": "1",
        "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "PYTHONUTF8": "1",
    }
    lookup_check = (
        "import json, shutil; "
        "print(json.dumps({tool: shutil.which(tool) for tool in ('ffmpeg', 'ffprobe')}))"
    )
    resolved = json.loads(subprocess.check_output(
        [str(python_path), "-I", "-S", "-c", lookup_check], cwd=checkout, env=environment,
        stderr=subprocess.DEVNULL, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW,
    ))
    if any(not resolved[name] or Path(resolved[name]).resolve() != path for name, path in media.items()):
        raise unavailable("The private OpenShorts lookup does not select the configured FFmpeg and FFprobe.")
    return environment


def verify_runtime(snapshot, token):
    try:
        if (snapshot["base_commit"], snapshot["port_commit"], snapshot["port_tree"], snapshot["patch_sha256"]) != (
            BASE_COMMIT, PORT_COMMIT, PORT_TREE, PATCH_DIGEST,
        ):
            raise unavailable("The queued OpenShorts provenance differs from the approved Windows port.")
        checkout = local_path(snapshot["checkout"], "checkout", directory=True)
        patch = local_path(snapshot["patch_path"], "reviewed patch")
        if digest_file(patch, token) != PATCH_DIGEST:
            raise unavailable("The OpenShorts patch SHA-256 differs from the reviewed artifact.")
        git = executable(snapshot["git_path"], "Git")
        git_env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
        git_env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS="1")

        def git_output(*args):
            assert_not_cancelled(token)
            return subprocess.check_output(
                [str(git), "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
                 "-C", str(checkout), *args],
                env=git_env, stderr=subprocess.DEVNULL, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW,
            ).decode("utf-8")

        root, commit, tree = git_output("rev-parse", "--show-toplevel", "HEAD", "HEAD^{tree}").splitlines()
        if (Path(root).resolve(), commit, tree) != (checkout, PORT_COMMIT, PORT_TREE):
            raise unavailable("The OpenShorts checkout does not match the exact tested commit and tree.")
        if git_output("show", "-s", "--format=%P", "HEAD").strip() != BASE_COMMIT:
            raise unavailable("The OpenShorts port parent is not the pinned upstream base.")
        entries = git_output("status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching")
        for entry in filter(None, entries.split("\0")):
            if not (entry.startswith("!! ") and entry[3:].split("/", 1)[0] in {".venv", "output"}):
                raise unavailable("The OpenShorts checkout is dirty outside the permitted runtime directories.")
        if any(entry[0] != "H" for entry in git_output("ls-files", "-v", "-z").split("\0") if entry):
            raise unavailable("The OpenShorts Git index hides tracked files from worktree verification.")
        try:
            launcher = confined_file(checkout, checkout / "windows_cli.py")
        except IntakeError as exc:
            raise unavailable("The pinned OpenShorts launcher is unavailable.") from exc
        python_path = executable(snapshot["python_path"], "Python")
        python_home = python_path.parent
        venv_config = python_path.parent.parent / "pyvenv.cfg"
        if venv_config.is_file():
            for line in venv_config.read_text(encoding="utf-8-sig").splitlines():
                key, _, value = line.partition("=")
                if key.strip() == "home":
                    python_home = local_path(value.strip(), "base Python", directory=True)
                    break
        llama_server = executable(snapshot["llama_server_path"], "llama.cpp server")
        llama_model = local_path(snapshot["llama_model_path"], "GGUF model")
        yolo_model = local_path(snapshot["yolo_model_path"], "YOLO weights")
        for key, model in (("llama_model_path", llama_model), ("yolo_model_path", yolo_model)):
            if digest_file(model, token) != MODEL_DIGESTS[key]:
                raise unavailable("An OpenShorts model differs from the qualified CPU profile.")
        media = {name: executable(snapshot[f"{name}_path"], name) for name in ("ffmpeg", "ffprobe")}
        environment = child_environment(media, checkout, python_path, python_home, llama_server)
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError, KeyError) as exc:
        raise unavailable("The OpenShorts pinned checkout or executable configuration could not be verified.") from exc
    return [str(python_path), str(launcher), "--llama-server", str(llama_server),
            "--model", str(llama_model), "--yolo-model", str(yolo_model)], environment


def read_json(path):
    with path.open("rb") as handle:
        data = handle.read(JSON_LIMIT + 1)
    if len(data) > JSON_LIMIT:
        raise ValueError("OpenShorts JSON exceeds the qualified profile size limit.")
    return data, json.loads(data)


def transcript_options(snapshot, raw, token):
    if snapshot["transcript_mode"] == "local_asr":
        model = local_path(snapshot["whisper_model_dir"], "local ASR model", directory=True)
        if not all((model / name).is_file() for name in ("config.json", "model.bin", "tokenizer.json")):
            raise unavailable("OpenShorts requires an existing faster-whisper model snapshot.")
        if digest_file(model / "model.bin", token) != MODEL_DIGESTS["whisper_model_bin"]:
            raise unavailable("The faster-whisper weights differ from the qualified OpenShorts model.")
        return ["--whisper-model", str(model)], None
    try:
        original = local_path(snapshot["transcript_path"], "external transcript")
        data, document = read_json(original)
        if not isinstance(document, dict) or not isinstance(document.get("segments"), list) or not document["segments"]:
            raise ValueError("External transcript requires segments.")
    except (IntakeError, OSError, ValueError) as exc:
        raise IntakeError("INPUT_REJECTED", "The configured OpenShorts external transcript is unreadable or invalid.", 422) from exc
    copied = raw / "external-transcript.json"
    with copied.open("xb") as handle:
        handle.write(data)
    return ["--transcript", str(copied)], sha256(data).hexdigest()


def free_loopback_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def run_openshorts(command, logs, environment, timeout, token, grace, assert_owner, marker, port):
    try:
        with start_owned_process(command, logs, "openshorts", token, grace, assert_owner,
                                 env=environment, cwd=logs.parent) as owned:
            deadline = time.monotonic() + timeout + 2
            while owned.poll() is None and time.monotonic() < deadline:
                if token.wait(0.05):
                    try:
                        marker.touch(exist_ok=False)
                    except OSError:
                        # Exiting the owned context still forces and verifies tree cleanup.
                        pass
                    stop_by = time.monotonic() + min(grace, 3)
                    while owned.poll() is None and time.monotonic() < stop_by:
                        time.sleep(0.05)
                    raise ProcessCancelled
            code = owned.returncode if owned.returncode is not None else 124
    finally:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.25)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise CleanupUnconfirmed("The OpenShorts private provider port still has a listener after cleanup.")
    assert_not_cancelled(token)
    return code


def source_offsets(detail, duration):
    start, end = detail.get("start"), detail.get("end")
    if all(type(value) in (int, float) for value in (start, end)) and 0 <= start < end <= duration:
        return start, end
    return None, None


def collect_candidates(source, root, output, stem, transcript_mode, record_transcript):
    metadata = {}
    metadata_path = output / f"{stem}_metadata.json"
    if metadata_path.is_file():
        try:
            _, parsed = read_json(confined_file(output, metadata_path))
            if isinstance(parsed, dict):
                metadata = parsed
        except (IntakeError, ValueError, OSError):
            pass  # Raw metadata remains in the execution directory for inspection.
    transcript = metadata.get("transcript")
    if transcript_mode == "local_asr" and isinstance(transcript, dict) and transcript.get("segments"):
        body = (json_value(transcript) + "\n").encode("utf-8")
        (output.parent / "local-asr-transcript.json").write_bytes(body)
        record_transcript(transcript_mode, sha256(body).hexdigest())
    shorts = metadata.get("shorts")
    artifacts = []
    for path in sorted(output.glob("*.mp4")):
        match = re.fullmatch(re.escape(stem) + r"_clip_([1-9]\d{0,3})\.mp4", path.name)
        if match is None:
            continue
        index = int(match[1]) - 1
        detail = shorts[index] if isinstance(shorts, list) and index < len(shorts) else None
        detail = detail if isinstance(detail, dict) else {}
        start, end = source_offsets(detail, source["duration_seconds"])
        title = detail.get("video_title_for_youtube_short")
        artifacts.append(Artifact(path, path.relative_to(root).as_posix(),
                                  title if isinstance(title, str) else None, source_start=start, source_end=end))
    return artifacts


def produce_openshorts(source, raw, logs, scratch, storage, snapshot, token, grace, assert_owner,
                       start_execution: Callable, record_transcript: Callable):
    command, environment = verify_runtime(snapshot, token)
    try:
        origin = confined_file(storage.sources, storage.root / source["stored_path"])
        if origin.suffix.lower() != ".mp4" or digest_file(origin, token) != snapshot["source_sha256"]:
            raise OSError("Source verification failed.")
    except (IntakeError, OSError) as exc:
        raise IntakeError("INPUT_REJECTED", "OpenShorts requires the verified managed source MP4.", 422) from exc
    transcript_mode = snapshot["transcript_mode"]
    options, transcript_hash = transcript_options(snapshot, raw, token)
    record_transcript(transcript_mode, transcript_hash)
    output = raw / "output"
    output.mkdir(exist_ok=False)
    locks = storage.root / "jobs" / ".openshorts-asr"
    locks.mkdir(exist_ok=True)
    if locks.resolve(strict=True) != locks:
        raise unavailable("The OpenShorts ASR lock directory is redirected.")
    marker = scratch / "openshorts.cancel"
    environment["TORCHINDUCTOR_CACHE_DIR"] = str(scratch / "torch-cache")
    port = free_loopback_port()
    timeout = snapshot["timeout_seconds"]
    (raw / "provenance.json").write_text(json_value({
        "profile": PROFILE, "port_commit": PORT_COMMIT, "port_tree": PORT_TREE, "patch_sha256": PATCH_DIGEST,
        "transcript_mode": transcript_mode, "transcript_sha256": transcript_hash, "provider_port": port,
        "timeout_seconds": timeout, "media_path": environment["PATH"],
    }) + "\n", encoding="utf-8")
    start_execution()
    command += ["--input", str(origin), "--output", str(output), "--asr-lock-dir", str(locks),
                "--port", str(port), "--cancel-file", str(marker), "--timeout", str(timeout), *options]
    code = run_openshorts(command, logs, environment, timeout, token, grace, assert_owner, marker, port)
    return code, collect_candidates(source, storage.root, output, origin.stem, transcript_mode, record_transcript)
