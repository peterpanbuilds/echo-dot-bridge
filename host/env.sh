# Sourced in a subshell or by the service. Keep desktop audio separate.
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
export PATH="$BASE/bin:/usr/local/bin:/usr/bin:/bin"
export XDG_CONFIG_HOME="$BASE/xdg/config" XDG_STATE_HOME="$BASE/xdg/state" XDG_CACHE_HOME="$BASE/xdg/cache"
# An optional private Ubuntu package tree takes precedence over system packages.
if [[ -d "$BASE/audio/usr" ]]; then
    U="$BASE/audio/usr"
    LIB="$U/lib/x86_64-linux-gnu"
    export PATH="$BASE/bin:$U/bin:/usr/local/bin:/usr/bin:/bin"
    export LD_LIBRARY_PATH="$LIB:$LIB/pulseaudio"
    export XDG_DATA_DIRS="$U/share:/usr/local/share:/usr/share"
    export PIPEWIRE_MODULE_DIR="$LIB/pipewire-0.3"
    export PIPEWIRE_CONFIG_DIR="$U/share/pipewire"
    export WIREPLUMBER_MODULE_DIR="$LIB/wireplumber-0.5"
    export WIREPLUMBER_DATA_DIR="$U/share/wireplumber"
    export WIREPLUMBER_CONFIG_DIR="$U/share/wireplumber"
    export PYTHONPATH="$U/lib/python3/dist-packages"
fi
unset PIPEWIRE_REMOTE PULSE_SINK PULSE_SOURCE
export PIPEWIRE_RUNTIME_DIR="/run/user/$(id -u)/echo-dotdot"
export XDG_RUNTIME_DIR="$PIPEWIRE_RUNTIME_DIR"
export PULSE_RUNTIME_PATH="$XDG_RUNTIME_DIR/pulse"
export PULSE_SERVER="unix:$PULSE_RUNTIME_PATH/native"
