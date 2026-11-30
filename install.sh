#!/usr/bin/env bash
# ProxMenux 简体中文一键安装器 —— 便捷入口
# 直接运行:  sudo bash install.sh
# 其他操作:  sudo bash install.sh --status | --uninstall | --no-cron
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${SCRIPT_DIR}/install.py"

if [ "$(id -u)" -ne 0 ]; then
    echo "请以 root 运行: sudo bash install.sh $*" >&2
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "错误: 未找到 python3" >&2
    exit 1
fi

exec python3 "$PY" "$@"
