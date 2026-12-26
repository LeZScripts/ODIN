#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export ODIN_TEST_OUTPUT
ODIN_TEST_OUTPUT=$(mktemp -d)
trap 'rm -rf "$ODIN_TEST_OUTPUT"' EXIT
(
  cd backend
  .venv/bin/python - <<'PY'
import selectors, socket, unittest

# Some restricted environments block asyncio's socket wakeups from worker threads.
try:
    with socket.socket():
        pass
except PermissionError:
    select = selectors.DefaultSelector.select
    def bounded_select(self, timeout=None):
        return select(self, 0.02 if timeout is None else min(timeout, 0.02))
    selectors.DefaultSelector.select = bounded_select

unittest.main(module=None, argv=["tests", "discover", "-s", "tests", "-v"])
PY
)
cd frontend
node --test --test-isolation=none tests/*.test.mjs
npm run build -- --outDir "$ODIN_TEST_OUTPUT/dist"
