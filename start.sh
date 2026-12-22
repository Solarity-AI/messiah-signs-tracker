#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
# 1-command start: checks every record and quote, builds the site and serves it on this computer.
# ./start.sh          check, build and serve (stop with Ctrl+C)
# ./start.sh --check  check, build, load the main pages once and stop
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/" >&2; exit 1; }
run() { uv run --quiet --no-project --python 3.13 --with-requirements requirements.txt python "$@"; }
run pipeline/validate.py --selftest --unique-locators
run site/build.py
if [ "${1:-}" = "--check" ]; then
  run - <<'PY'
import functools, http.server, json, pathlib, threading, urllib.request
handler = functools.partial(type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory="site/dist")
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}/"
pages = ["index.html", "signs.html", "compare.html", "method.html"]
for page in pages:
    with urllib.request.urlopen(base + page) as answer:
        assert answer.status == 200 and answer.read()
records = [r for f in pathlib.Path("data/signs").glob("*.json") for r in json.loads(f.read_text(encoding="utf-8"))]
quotes = [q["verification"] for r in records for q in r["quotes"]]
audited = sum(bool((r.get("review") or {}).get("claude_audit")) for r in records)
print(f"{len(records)} records, {quotes.count('matched')} quotes match, {quotes.count('not_checked')} unchecked, {audited} records with a status audit")
print(f"OK: every record passed its checks and the site's {len(pages)} main pages answered")
PY
else
  echo "Open http://127.0.0.1:8000/ (stop with Ctrl+C)"
  exec uv run --quiet --no-project --python 3.13 python -m http.server 8000 --bind 127.0.0.1 --directory site/dist
fi
