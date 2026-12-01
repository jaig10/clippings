#!/usr/bin/env bash
set -Eeuo pipefail
root="$PWD"
evidence="$root/evidence-phase1c"
mkdir -p "$evidence"
work="$(mktemp -d "$RUNNER_TEMP/supoclip-phase1c.XXXXXX")"
cd "$work"
pin=0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53
git init supoclip
git -C supoclip remote add origin https://github.com/FujiwaraChoki/supoclip.git
git -C supoclip fetch --depth=1 origin "$pin"
git -C supoclip checkout --detach FETCH_HEAD
test "$(git -C supoclip rev-parse HEAD)" = "$pin"
unzip -p "$root/evidence/phase-1b-review-evidence.zip" inputs/sample-bridge.mp4 > sample.mp4
echo '8c646876fa8660ab4e059bf49fccf8980bef9b99128ed3e7ebf785cc15ed6c0d  sample.mp4' | sha256sum --check

export SELF_HOST=true MEDIA_STORAGE=local BACKEND_CPU_ONLY=true
export TRANSCRIPTION_PROVIDER=whisper WHISPER_MODEL_SIZE=tiny
export LLM=ollama:qwen2.5:3b OLLAMA_BASE_URL=http://model:11434/v1
export EMBED_CRON_WORKER=0 FX_RUNTIME=off CLIP_EDGE_LISTEN=off
export CLIP_RENDER_CONCURRENCY=1 VIDEO_JOB_USER_CONCURRENCY=1 MAX_CLIPS=1 FAST_MODE_MAX_CLIPS=1
export FFMPEG_ENCODE_THREADS=2 SPEAKER_FRAMING=false
export BACKEND_AUTH_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
compose=(docker compose -p phase1c -f "$work/supoclip/docker-compose.yml" -f "$root/tools/phase1c/compose.yml")
as_compose() { "${compose[@]}" "$@" 2>> "$evidence/compose-stderr.log"; }
cleanup() {
  local status=$?
  set +e
  if (( status != 0 )); then
    printf 'Exit %s after stage: %s\n' "$status" "${smoke_stage:-setup}" > "$evidence/smoke-failure.txt"
  fi
  as_compose ps -a > "$evidence/compose-ps-before-cleanup.txt"
  as_compose logs --no-color > "$evidence/compose.log"
  docker stats --no-stream --format '{{json .}}' > "$evidence/docker-stats-final.jsonl" 2>/dev/null
  SECONDS=0
  as_compose down -v --remove-orphans > "$evidence/cleanup.log"
  local down_status=$?
  echo "cleanup_seconds=$SECONDS compose_down_exit=$down_status" | tee -a "$evidence/cleanup.log"
  docker ps -aq --filter label=com.docker.compose.project=phase1c | tee "$evidence/remaining-containers.txt"
  if [[ $status = 0 && ( $down_status != 0 || -s "$evidence/remaining-containers.txt" ) ]]; then status=1; fi
  exit "$status"
}
trap cleanup EXIT
export OMP_NUM_THREADS=2
smoke_stage=environment
{
  git -C supoclip rev-parse HEAD
  uname -a
  nproc
  free -m
  df -h "$work"
  docker version
} > "$evidence/environment.txt"
as_compose config --services > "$evidence/compose-services.txt"
SECONDS=0
smoke_stage=dependency-start
as_compose up -d postgres redis model
as_compose exec -T model ollama pull qwen2.5:3b > "$evidence/model-pull.log" 2>&1 &
model_pull=$!
smoke_stage=backend-build
if ! as_compose build backend worker > "$evidence/build.log"; then
  tail -n 55 "$evidence/build.log"
  exit 1
fi
smoke_stage=model-pull
wait "$model_pull"
docker image inspect ollama/ollama:latest --format '{{json .RepoDigests}}' > "$evidence/model-image.json"
as_compose exec -T model ollama list > "$evidence/model-list.txt"
smoke_stage=api-and-worker-readiness
as_compose up -d --no-build --no-deps backend worker
export SUPOCLIP_START_CLOCK="$(python3 -c 'import time; print(time.monotonic())')"
for attempt in $(seq 1 90); do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/health/worker > "$evidence/health-worker.json" 2>/dev/null; then break; fi
  sleep 2
done
curl -fsS http://127.0.0.1:8000/health/worker > "$evidence/health-worker.json"
curl -fsS http://127.0.0.1:8000/health/db > "$evidence/health-db.json"
curl -fsS http://127.0.0.1:8000/health/redis > "$evidence/health-redis.json"
as_compose exec -T backend ffprobe -version > "$evidence/ffprobe-version.txt"
printf 'dependency_build_and_start_seconds=%s\n' "$SECONDS" | tee "$evidence/startup.txt"
smoke_stage=create-local-test-identity
as_compose exec -T postgres psql -v ON_ERROR_STOP=1 -U supoclip -d supoclip -c \
  "INSERT INTO users (id,name,email,\"emailVerified\",plan,is_admin) VALUES ('phase1c-local-review','Phase 1C','phase1c@example.invalid',true,'free',false);"
docker stats --no-stream --format '{{json .}}' > "$evidence/docker-stats-idle.jsonl"
smoke_stage=upload-process-and-retrieve
python3 "$root/tools/phase1c/smoke.py" sample.mp4 "$evidence" &
smoke=$!
measured=$SECONDS
while kill -0 "$smoke" 2>/dev/null; do
  if (( SECONDS - measured >= 5 )); then
    docker stats --no-stream --format '{{json .}}' >> "$evidence/docker-stats-processing.jsonl"
    measured=$SECONDS
  fi
  sleep 1
done
wait "$smoke"
smoke_stage=media-validation
backend_container="$(as_compose ps -q backend)"
docker cp "$evidence/clip.mp4" "$backend_container:/tmp/phase1c-retrieved-clip.mp4"
as_compose exec -T backend ffprobe -v error -show_entries 'format=duration,size:stream=codec_type,codec_name,width,height,display_aspect_ratio' -of json /tmp/phase1c-retrieved-clip.mp4 | tee "$evidence/ffprobe.json"
python3 - "$evidence/ffprobe.json" <<'PY'
import json, sys
data=json.load(open(sys.argv[1]))
assert float(data["format"]["duration"]) > 0
assert any(s.get("codec_type") == "video" and s["height"] > s["width"] for s in data["streams"])
assert any(s.get("codec_type") == "audio" for s in data["streams"])
PY
as_compose exec -T backend ffmpeg -nostdin -v error -xerror -i /tmp/phase1c-retrieved-clip.mp4 -map 0:v:0 -map 0:a:0 -f null - > "$evidence/full-decode.log" 2>&1
echo 'Full FFmpeg decode exit: 0' | tee -a "$evidence/full-decode.log"
sha256sum "$evidence/clip.mp4" | tee "$evidence/clip.sha256"
