#!/bin/sh
# Serves a small open model on CPU with llama.cpp's OpenAI-compatible server, on this host only (127.0.0.1).
#   pod/serve-cpu.sh <llama.cpp folder> <model.gguf> [port] [threads]
# The CPU smoke test uses Qwen3-4B (Apache-2.0), Q4_K_M, from Qwen/Qwen3-4B-GGUF at commit bc640142c66e1fdd12af0bd68f40445458f3869b.
set -eu
LLAMA=$1; MODEL=$2; PORT=${3:-8080}; THREADS=${4:-4}
exec "$LLAMA/llama-server" -m "$MODEL" --host 127.0.0.1 --port "$PORT" --jinja -c 32768 -np 1 -t "$THREADS" --no-webui --seed 1
