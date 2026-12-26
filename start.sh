#!/usr/bin/env sh
# Start NEXUS on this computer (Linux and macOS). On Windows: start.bat
cd "$(dirname "$0")" || exit 1
PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
exec "$PY" scripts/start.py "$@"
