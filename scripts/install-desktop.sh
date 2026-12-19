#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TEMPLATE="${PROJECT_DIR}/assets/ignorecorder.desktop.in"
ICON_SOURCE="${PROJECT_DIR}/src/ignorecorder/assets/icon.png"

EXEC_PATH="${1:-}"
if [[ -z "${EXEC_PATH}" ]]; then
    if command -v ignorecorder >/dev/null 2>&1; then
        EXEC_PATH="$(command -v ignorecorder)"
    else
        echo "Error: 'ignorecorder' command not found in PATH." >&2
        echo "Install the package first (e.g. 'pip install .') or pass the executable path:" >&2
        echo "  $0 /path/to/venv/bin/ignorecorder" >&2
        exit 1
    fi
fi

if [[ ! -f "${TEMPLATE}" ]]; then
    echo "Error: Desktop template not found at ${TEMPLATE}" >&2
    exit 1
fi

DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
APPS_DIR="${DATA_HOME}/applications"
ICONS_DIR="${DATA_HOME}/icons"
mkdir -p "${APPS_DIR}" "${ICONS_DIR}"

if [[ -f "${ICON_SOURCE}" ]]; then
    ICON_TARGET="${ICONS_DIR}/ignorecorder.png"
    cp -p "${ICON_SOURCE}" "${ICON_TARGET}"
    ICON_VALUE="${ICON_TARGET}"
else
    ICON_VALUE="audio-recorder"
fi

TARGET_APP="${APPS_DIR}/ignorecorder.desktop"
sed \
    -e "s|@EXEC_PATH@|${EXEC_PATH}|g" \
    -e "s|@ICON_PATH@|${ICON_VALUE}|g" \
    "${TEMPLATE}" > "${TARGET_APP}"
chmod +x "${TARGET_APP}"

echo "Installed application menu entry: ${TARGET_APP}"
if [[ "${ICON_VALUE}" != "audio-recorder" ]]; then
    echo "Installed application icon: ${ICON_VALUE}"
fi

if command -v xdg-user-dir >/dev/null 2>&1; then
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
    if [[ -n "${DESKTOP_DIR}" && -d "${DESKTOP_DIR}" ]]; then
        cp -p "${TARGET_APP}" "${DESKTOP_DIR}/ignorecorder.desktop"
        if command -v gio >/dev/null 2>&1; then
            gio set "${DESKTOP_DIR}/ignorecorder.desktop" metadata::trusted true 2>/dev/null || true
        fi
        echo "Installed Desktop shortcut: ${DESKTOP_DIR}/ignorecorder.desktop"
    fi
fi
