#!/bin/bash
# Build a review package: commits, stat and diff, without golden fixtures, notebooks and data.
# Usage: review-package.sh OUT_FILE BASE HEAD   (run from the repository root)
set -euo pipefail
out=$1
{
  git log --oneline "$2..$3"
  git diff --stat "$2" "$3"
  git diff -U10 "$2" "$3" -- . ':!tests/fixtures/golden' ':!*.ipynb' ':!data'
} > "$out"
wc -l "$out"
