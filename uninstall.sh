#!/bin/sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for PYTHON_EXEC in "${SKILL_COMPASS_PYTHON:-}" python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  [ -n "$PYTHON_EXEC" ] || continue
  command -v "$PYTHON_EXEC" >/dev/null 2>&1 || continue
  if "$PYTHON_EXEC" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' 2>/dev/null; then
    exec "$PYTHON_EXEC" "$PROJECT_DIR/scripts/macos_installer.py" uninstall "$@"
  fi
done
printf '%s\n' 'Skill Compass requires Python 3.11+.' >&2
exit 4
