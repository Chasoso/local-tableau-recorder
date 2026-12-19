#!/bin/zsh
set -eu
cd "${0:A:h}"
key="$PWD/runtime/recorder.key"
if [[ ! -f "$key" ]]; then
  echo "先に Install.command を実行してください。"
  exit 1
fi
exec /usr/bin/python3 recorder_bridge.py "$key"
