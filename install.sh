#!/bin/bash
# Stage a fresh per-user installation. Do not start services or touch the speaker.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
base="$HOME/.local/share/echo-dotdot"
units="$HOME/.config/systemd/user"
if (( EUID == 0 )); then echo "Run as the intended non-root user." >&2; exit 1; fi
for item in "$base" "$units/echo-dotdot.service" "$units/echo-dotdot-tunnel.service"; do
    if [[ -e "$item" || -L "$item" ]]; then
        echo "Refusing to overwrite $item" >&2
        exit 1
    fi
done
python3 -B -c 'import tomllib, secrets'
mkdir -p -- "$HOME/.local/share" "$units"
mkdir -- "$base"
mkdir -- "$base/bin" "$base/bridge"
install -m 700 host/voice-stack "$base/bin/"
install -m 600 host/env.sh host/status.py "$base/"
install -m 600 config.example.toml "$base/bridge/config.local.toml"
python3 -B - "$base/bridge/.env" <<'PY'
import secrets
import sys

with open(sys.argv[1], "x", encoding="ascii") as out:
    out.write("DOTDOT_TOKEN=" + secrets.token_hex(32) + "\n")
PY
python3 -B "$base/status.py" --config-only
for unit in echo-dotdot.service echo-dotdot-tunnel.service; do
    (set -o noclobber; cat "systemd/$unit" > "$units/$unit")
done
echo "Staged. Install dotdot binaries and follow the setup guide before enabling services."
