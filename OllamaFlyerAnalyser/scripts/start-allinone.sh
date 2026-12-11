#!/usr/bin/env bash
# Startet im Container: llama-server (Modell), model-bridge und die Weboberfläche.
# Endet einer der drei Prozesse, stoppt der Container (Docker startet ihn dann neu).
set -euo pipefail

MODEL_DIR=${MODEL_DIR:-/models}
GGUF_FILE=${GGUF_FILE:-NuExtract3-Q4_K_M.gguf}
GGUF_MMPROJ=${GGUF_MMPROJ:-mmproj-NuExtract3-BF16.gguf}

for file in "$GGUF_FILE" "$GGUF_MMPROJ"; do
  if [ ! -f "$MODEL_DIR/$file" ]; then
    echo "FEHLER: Modelldatei $MODEL_DIR/$file fehlt." >&2
    echo "Modell nach OllamaFlyerAnalyser/models/ laden (siehe README im Hauptordner)." >&2
    exit 1
  fi
done

# Die Prozesse sprechen nur innerhalb des Containers über localhost miteinander.
export LLAMA_BASE_URL=http://127.0.0.1:8080
export MLX_BASE_URL=http://127.0.0.1:8081

/app/llama-server \
  --model "$MODEL_DIR/$GGUF_FILE" \
  --mmproj "$MODEL_DIR/$GGUF_MMPROJ" \
  --host 127.0.0.1 --port 8080 \
  --ctx-size "${LLAMA_CTX_SIZE:-20480}" \
  --parallel 1 \
  --jinja \
  --load-mode none \
  --reasoning-budget "${MLX_THINKING_BUDGET:-2048}" &

uvicorn app.llama_server:app --host 127.0.0.1 --port 8081 --workers 1 &

uvicorn app.main:app --host 0.0.0.0 --port 8000 &

# docker stop: alle Prozesse sauber beenden.
trap 'kill -TERM $(jobs -p) 2>/dev/null; wait; exit 0' TERM INT

wait -n || true
echo "Ein Prozess im Flyer-Analyser wurde beendet, Container stoppt." >&2
kill -TERM $(jobs -p) 2>/dev/null || true
exit 1
