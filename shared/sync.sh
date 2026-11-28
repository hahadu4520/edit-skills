#!/usr/bin/env bash
# 跨平台统一调用 shared/sync.py 将共用组件打包分发到各独立插件
set -e
python3 "$(dirname "$0")/sync.py" "$@"
