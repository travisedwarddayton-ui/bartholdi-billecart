#!/usr/bin/env bash
# The GPU window for tools/embed_2048.py, as one deliberate sequence.
#
# The 4090 holds one model at a time. Chat (vllm-chat.service, :8000) and the Beta
# recogniser (beta-asr.service, :8103) are stopped THROUGH SYSTEMD, never kill -9:
# vllm-chat is Restart=always with an ExecStartPre that waits at most 300 s for VRAM
# and then starts anyway, so a raw kill would put chat back beside the embedder
# within minutes. Restore is `systemctl start vllm-chat`, which Wants beta-asr and
# so brings the recogniser back with it.
#
# Refuses when a render holds the card (blender, ffmpeg, melt, kdenlive, comfyui):
# a render outranks this job, see model.sh. Never restores chat by any other path.
#
#   bash tools/embed_2048_window.sh          # from the repo root, ~4 to 6 minutes
set -u
cd "$(dirname "$0")/.." || exit 1
PY=~/.venvs/billecart/bin/python
SERVE_EMBED=/mnt/projects/dev/framework-graph/serve_embed.sh
LOG=/tmp/embed-serve.log
say() { printf '%s  %s\n' "$(date -u +%H:%M:%S)" "$*"; }

for p in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null); do
  cmd=$(ps -o comm= -p "$p" 2>/dev/null | tr -d ' ')
  case "$cmd" in blender|ffmpeg|melt|kdenlive|comfyui)
    say "REFUSING: $cmd (pid $p) is rendering on the 4090"; exit 3;; esac
done
if curl -s -m 3 http://127.0.0.1:8002/v1/models >/dev/null 2>&1; then
  say "embedder already up on :8002; using it as is"
  ALREADY_UP=1
else
  ALREADY_UP=0
  say "stopping vllm-chat.service and beta-asr.service through systemd"
  sudo systemctl stop vllm-chat.service beta-asr.service || { say "systemctl stop failed"; exit 1; }
  for i in $(seq 1 30); do
    free=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1)
    [ "$free" -gt 18000 ] && break
    sleep 2
  done
  say "card free: ${free} MiB"
  [ "$free" -gt 18000 ] || { say "card did not free; restoring chat"; sudo systemctl start vllm-chat.service; exit 1; }
  say "launching serve_embed.sh"
  setsid nohup bash "$SERVE_EMBED" >"$LOG" 2>&1 < /dev/null &
  ready=0
  for i in $(seq 1 90); do
    if curl -s -m 2 http://127.0.0.1:8002/v1/models >/dev/null 2>&1; then ready=1; break; fi
    sleep 3
  done
  if [ "$ready" != 1 ]; then
    say "embedder did not come up; tail of $LOG:"; tail -20 "$LOG"
    pkill -f 'vllm serve Qwen/Qwen3-Embedding-8B' || true
    sudo systemctl start vllm-chat.service; exit 1
  fi
  say "embedder ready on :8002"
fi

say "embedding"
"$PY" tools/embed_2048.py --embed
rc=$?
say "embed exit $rc"

if [ "$ALREADY_UP" = 0 ]; then
  say "stopping the embedder"
  pkill -f 'vllm serve Qwen/Qwen3-Embedding-8B' || true
  for i in $(seq 1 30); do
    free=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1)
    [ "$free" -gt 18000 ] && break
    sleep 2
  done
  say "card free: ${free} MiB; starting vllm-chat.service (pulls beta-asr.service)"
  sudo systemctl start vllm-chat.service || say "systemctl start vllm-chat failed"
  for i in $(seq 1 100); do
    if curl -s -m 2 http://127.0.0.1:8000/v1/models >/dev/null 2>&1; then say "chat ready on :8000"; break; fi
    sleep 3
  done
  curl -s -m 2 http://127.0.0.1:8000/v1/models >/dev/null 2>&1 || say "WARNING: :8000 not ready after 300 s"
  for i in $(seq 1 40); do
    if curl -s -m 2 http://127.0.0.1:8103/ >/dev/null 2>&1 || systemctl is-active --quiet beta-asr.service; then break; fi
    sleep 3
  done
  say "beta-asr: $(systemctl is-active beta-asr.service)  vllm-chat: $(systemctl is-active vllm-chat.service)"
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
fi
exit $rc
