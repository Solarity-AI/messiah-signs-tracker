#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
# Every minute: collect finished research runs, import each new one, validate, and push it to main (Pages deploys).
# Owner decision 2026-12-12: publish each tradition the moment its research finishes. Stops when nothing is in flight
# and every finished run is published, or after 3.5 h.
cd "$(dirname "$0")/.." || exit 1
export PYTHONIOENCODING=utf-8
end=$(( $(date +%s) + 12600 ))
while [ "$(date +%s)" -lt "$end" ]; do
  out=$(node pipeline/deep_research.mjs collect 2>&1); echo "$out" | grep -E "✅|❌" | grep -v "nothing in flight"
  for f in research/*-stage-full.json; do
    [ -e "$f" ] || continue
    code=$(basename "$f" -stage-full.json); dest="data/signs/$code.json"
    if [ ! -e "$dest" ] || [ "$f" -nt "$dest" ]; then
      if python pipeline/import_research.py "$code" && python pipeline/validate.py; then
        git add data/signs research && git commit -q -m "Publish $code signs from research (#1)" && git push -q origin main && echo "✅ $code published $(date +%H:%M)"
      else
        echo "❌ $code import or validation failed $(date +%H:%M)"; git checkout -- "$dest" 2>/dev/null; touch "$dest"
      fi
    fi
  done
  git add research/ledger.csv && git commit -q -m "Research ledger update (#1)" 2>/dev/null && git push -q origin main
  echo "$out" | grep -q "nothing in flight" && { echo "✅ all runs finished $(date +%H:%M)"; exit 0; }
  sleep 60
done
echo "⚠ 3.5 h limit reached $(date +%H:%M)"; exit 1
