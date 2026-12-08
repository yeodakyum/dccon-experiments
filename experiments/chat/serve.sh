#!/usr/bin/env bash
# Run the chat demo on the GPU server: the SLM (llama.cpp) and chat_server.py, both in Docker.
#
#   bash experiments/chat/serve.sh up       # start both; the page is on the server's 127.0.0.1:18000
#   bash experiments/chat/serve.sh down     # stop both
#   ssh -N -L 8000:127.0.0.1:18000 snu-gpu  # on the Mac; then open http://127.0.0.1:8000
#
# llama.cpp serves the SLM from a GGUF build; the model is cached on NFS (/hf).
# If Docker does not answer after a reboot, start the user's daemon first:
#   setsid nohup dockerd-rootless.sh --host "$DOCKER_HOST" >> ~/dockerd-rootless.log 2>&1 < /dev/null &
set -euo pipefail

export DOCKER_HOST="${DOCKER_HOST:-unix:///run/user/$(id -u)/study-signal-docker.sock}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HF_CACHE="${HF_CACHE:-/mnt/main/nsu102/hf}"
GPU="${GPU:-1}"                                  # 1, 2, or 3 (see env/docker.sh)
PORT="${PORT:-18000}"
MODEL="${MODEL:-ggml-org/Qwen3.5-4B-GGUF:Q8_0}"
EMBEDDER="${EMBEDDER:-bge-m3}"                  # bge-m3, me5-large, or qwen3-emb-0.6b (configs/embedders.yaml)

[[ "${1:-}" == up || "${1:-}" == down ]] || { echo "usage: $0 up|down" >&2; exit 2; }
docker rm -f dccon-slm dccon-chat >/dev/null 2>&1 || true
[[ "$1" == down ]] && exit 0

docker network inspect dccon >/dev/null 2>&1 || docker network create dccon >/dev/null
docker run -d --name dccon-slm --network dccon --device "nvidia.com/gpu=gpu$GPU" \
  -e HF_HOME=/hf -v "$HF_CACHE:/hf" ghcr.io/ggml-org/llama.cpp:server-cuda \
  -hf "$MODEL" --no-mmproj --reasoning off -ngl 99 -c 8192 -np 2 \
  --host 0.0.0.0 --port 8081 --alias qwen3.5-4b
docker run -d --name dccon-chat --network dccon --device "nvidia.com/gpu=gpu$GPU" --shm-size=16g \
  -e HF_HUB_OFFLINE=1 -v "$ROOT:/work" -v "$HF_CACHE:/hf" -w /work -p "127.0.0.1:$PORT:8000" \
  dccon-main python3 experiments/scripts/chat_server.py --host 0.0.0.0 --slm-url http://dccon-slm:8081 \
  --embedder "$EMBEDDER"
echo "started. Logs: docker logs -f dccon-slm | dccon-chat. Page: 127.0.0.1:$PORT on this server."
