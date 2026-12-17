#!/bin/sh
here=$(cd "$(dirname "$0")" && pwd)
for candidate in "$here/../.venv/bin/python" "$here/../.venv/Scripts/python.exe" python3 python py; do
  if "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    exec "$candidate" "$here/dune.py" "$@"
  fi
done
echo "dune: Python 3.9 or newer was not found, so the architecture checks did not run." >&2
exit 1
