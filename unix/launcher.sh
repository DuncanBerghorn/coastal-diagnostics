#!/bin/sh
set -eu
umask 077
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
here=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
system=$(uname -s)
notice(){
    printf '%s\n' "$1" >&2
    if [ "$system" = Darwin ]; then
        /usr/bin/osascript -e 'on run argv' -e 'display dialog (item 1 of argv) with title "Coastal Diagnostics" buttons {"OK"} default button "OK"' -e 'end run' "$1" >/dev/null || :
    elif command -v zenity >/dev/null 2>&1 && [ -z "${QT_QPA_PLATFORM:-}" ]; then
        zenity --info --title='Coastal Diagnostics' --text="$1" || :
    fi
}
if [ "$system" = Darwin ]; then
    base="$HOME/Library/Application Support/Coastal Diagnostics"
    app="$(dirname "$here")/Resources"
    export MACOSX_DEPLOYMENT_TARGET=14.0
    if [ "$(uname -m)" != arm64 ] || [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 14 ]; then
        notice "This edition requires an Apple silicon Mac with macOS 14 or newer."; exit 1
    fi
else
    app="$here"
    base="$HOME/.local/share/Coastal Diagnostics"
    if [ "$system" != Linux ] || [ "$(uname -m)" != x86_64 ]; then
        notice "Use the x86-64 Linux desktop edition on a compatible system."; exit 1
    fi
    if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -z "${QT_QPA_PLATFORM:-}" ]; then export QT_QPA_PLATFORM='wayland;xcb'; fi
fi
uv="$here/uv"
runtime="$base/runtime-4.2.0"
venv="$runtime/env"
if [ -L "$base" ] || [ -L "$runtime" ] || [ -L "$base/History" ]; then
    notice "Use an unlinked local Coastal Diagnostics data folder."; exit 1
fi
mkdir -p "$base"
if [ "$(CDPATH= cd -P "$base" && pwd)" != "$base" ]; then
    notice "Use a local folder without symbolic links."; exit 1
fi
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV UV_INDEX_URL UV_EXTRA_INDEX_URL UV_INDEX UV_DEFAULT_INDEX UV_FIND_LINKS UV_PYTHON_INSTALL_MIRROR
export UV_PYTHON_INSTALL_DIR="$runtime/python" UV_CACHE_DIR="$runtime/cache" UV_NO_CONFIG=1 UV_NO_PROGRESS=1
if [ ! -x "$venv/bin/python" ] || [ ! -f "$runtime/ready" ] || [ ! -f "$runtime/installed-files.json" ]; then
    if [ "${1:-}" = --uninstall ]; then
        notice "No complete runtime was found. See README.txt for removal and recovery instructions."; exit 1
    fi
    if ! mkdir "$runtime" 2>/dev/null; then
        notice "Setup is already running or incomplete. See README.txt for recovery instructions."; exit 1
    fi
    cd "$runtime"
    notice "First launch downloads a private Python runtime and desktop libraries from Astral and PyPI. Allow a few minutes. Future launches work offline."
    if ! ( "$uv" python install --no-bin 3.12.16 &&
        "$uv" venv --managed-python --python 3.12.16 "$venv" &&
        "$uv" pip install --python "$venv/bin/python" --only-binary :all: --require-hashes -r "$app/locked.txt" &&
        "$venv/bin/python" -BI -c 'import PySide6.QtWidgets, PySide6.QtSvg, reportlab, psutil, cryptography, sqlite3; assert hasattr(sqlite3.Connection,"serialize")' ) >"$runtime/setup.log" 2>&1; then
        notice "Setup could not finish. Check your internet connection and system libraries. See $runtime/setup.log for details."; exit 1
    fi
    touch "$runtime/ready"
    if ! "$venv/bin/python" -BI "$app/removal.py" --record-install; then
        notice "The private runtime could not be verified. See README.txt for recovery instructions."; exit 1
    fi
fi
cd "$HOME"
if [ "$system" = Linux ] && [ -z "${QT_QPA_PLATFORM:-}" ] && [ -z "${DISPLAY:-}" ]; then
    notice "Launch from a graphical Linux desktop."; exit 1
fi
if [ "${1:-}" = --self-test ]; then
    exec "$venv/bin/python" -BEs "$app/coastal.py" --self-test
fi
if [ "${1:-}" = --uninstall ]; then
    exec "$venv/bin/python" -BEs "$app/coastal.py" --uninstall
fi
exec "$venv/bin/python" -BEs "$app/coastal.py"
