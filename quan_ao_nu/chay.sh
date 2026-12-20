#!/bin/sh
# Ubuntu/Linux. Cách dùng giống chay.bat:  bash chay.sh [kiem-tra | them-giong <ten> <file>]
set -eu
ROOT=$(cd "$(dirname "$0")" && pwd)
[ -x "$ROOT/.venv/bin/python" ] || { echo "Chưa cài. Xem CAI_DAT_UBUNTU.md" >&2; exit 1; }
PATH="$ROOT/.venv/bin:$PATH"
export PATH PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1
exec "$ROOT/.venv/bin/python" -I "$ROOT/cong_cu/render.py" "$@"
