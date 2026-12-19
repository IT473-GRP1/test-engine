#!/usr/bin/env bash
# One-time local setup. Everything is installed inside backend/ and nothing system-wide:
#   .tools/bootstrap  small venv that holds uv (built from any python3 >= 3.9 on PATH)
#   .tools/python     standalone CPython 3.15 (and 3.12 for the Postgres helper) managed by uv
#   .tools/pg         Python 3.12 venv with pgserver, which ships PostgreSQL binaries
#   .venv             the API's Python 3.15 environment (requirements-dev.txt, hash-checked)
#
# Re-running is safe. Then: scripts/local-db.sh start && .venv/bin/python -m app.cli migrate
set -euo pipefail
cd "$(dirname "$0")/.."
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
export UV_NO_MODIFY_PATH=1 UV_PYTHON_PREFERENCE=only-managed

BOOT=.tools/bootstrap
if [[ ! -x "$BOOT/bin/uv" ]]; then
  python3 -m venv "$BOOT"
  "$BOOT/bin/pip" install --quiet --disable-pip-version-check "uv==0.14.0"
fi
UV="$BOOT/bin/uv"

"$UV" python install --no-bin 3.15 3.12

[[ -x .venv/bin/python ]] || "$UV" venv --python 3.15 .venv
"$UV" pip sync --python .venv/bin/python --require-hashes requirements-dev.txt

[[ -x .tools/pg/bin/python ]] || "$UV" venv --python 3.12 .tools/pg
"$UV" pip install --python .tools/pg/bin/python "pgserver==0.1.4"

[[ -f .env ]] || cp .env.example .env
echo
echo "Done. Next:"
echo "  scripts/local-db.sh start"
echo "  .venv/bin/python -m app.cli migrate && .venv/bin/python -m app.cli seed-demo"
echo "  .venv/bin/uvicorn app.main:app --reload --port 8000"
echo "  .venv/bin/python -m pytest"
