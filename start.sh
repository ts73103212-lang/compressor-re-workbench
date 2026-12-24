#!/bin/sh
cd "$(dirname "$0")" || exit 1
for p in python3.13 python3.12 python3; do command -v $p >/dev/null 2>&1 && exec $p tools/launch.py "$@"; done
echo "Python 3.12 または 3.13 を導入してください"; exit 1
