#!/bin/sh
set -eu
cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
if [ -n "${MLX_PYTHON:-}" ]; then
  mlx_python="$MLX_PYTHON"
elif [ -x "$HOME/nuextract-env/bin/python" ]; then
  mlx_python="$HOME/nuextract-env/bin/python"
elif [ -x .venv-mlx/bin/python ]; then
  mlx_python=.venv-mlx/bin/python
else
  echo 'MLX-Umgebung fehlt. Siehe README.md oder MLX_PYTHON setzen.' >&2
  exit 1
fi
exec "$mlx_python" -m uvicorn app.mlx_server:app --host "${MLX_HOST:-127.0.0.1}" --port "${MLX_PORT:-8081}" --workers 1
