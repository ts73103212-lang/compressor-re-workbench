#!/bin/sh
# 引数なし: 本番と同じ設定で起動 / デモ: ./start.sh --demo / スマホからも開く: ./start.sh --demo --lan
cd "$(dirname "$0")" || exit 1
N=node; [ -x runtime/node ] && N=runtime/node
"$N" -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=13)?0:1)' 2>/dev/null || { echo "Node.js 22.13 以上が必要です（https://nodejs.org）"; exit 1; }
exec "$N" server/index.js "$@"
