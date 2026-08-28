#!/usr/bin/env bash
# テストは標準ライブラリの unittest だけで動く(pytest 不要)。
set -euo pipefail
cd "$(dirname "$0")"
PYTHONPATH=src:tests python3 -m unittest discover -s tests "$@"
