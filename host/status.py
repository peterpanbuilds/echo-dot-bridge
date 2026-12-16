"""Inspect the paired bridge without opening another satellite session."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib
from datetime import datetime

ROOT = Path(__file__).resolve().parent
BRIDGE = "echo-dotdot.service"
TUNNEL = "echo-dotdot-tunnel.service"


def require(ok, reason):
    if not ok:
        raise SystemExit("NOT READY: " + reason)


def output(*args):
    return subprocess.check_output(args, text=True, timeout=8).strip()


def prop(unit, name):
    return output("systemctl", "--user", "show", "-p", name, "--value", unit)


def connections():
    return output("ss", "-Htnp", "state", "established",
                  "( sport = :8765 or dport = :8765 )").splitlines()


def inspect(cfg):
    for unit in (BRIDGE, TUNNEL):
        require(prop(unit, "ActiveState") == "active", unit + " inactive")
    invocation = prop(BRIDGE, "InvocationID")
    require(re.fullmatch("[0-9a-f]{32}", invocation), "missing bridge invocation")
    listeners = output("ss", "-Hltnp", "sport = :8765").splitlines()
    require(len(listeners) == 1 and listeners[0].split()[3] == "127.0.0.1:8765"
            and '"dotdot",' in listeners[0], "unexpected listener")
    links = connections()
    server = [row.split() for row in links if '"dotdot",' in row
              and row.split()[2] == "127.0.0.1:8765"]
    require(len(server) == 1, "waiting for a single paired satellite")
    peer = server[0][3]
    tunnel_pid = prop(TUNNEL, "MainPID")
    direct = any(row.split()[2:4] == [peer, "127.0.0.1:8765"]
                 and f'"ssh",pid={tunnel_pid},' in row for row in links)
    if not direct:
        import sys
        kit = ROOT / "timer-kit"
        require((kit / "timers/check.py").is_file(), "missing matching SSH tunnel")
        sys.path.insert(0, str(kit))
        try:
            from timers.check import paired
            relay = prop("dot-timer.service", "MainPID")
            sockets = output("ss", "-Hxnp", "state", "established").splitlines()
            require(paired(links, peer, tunnel_pid, relay, sockets), "missing matching SSH tunnel")
        finally:
            sys.path.pop(0)
    events = output("journalctl", "--user", "--no-pager", "-o", "cat",
                    "_SYSTEMD_INVOCATION_ID=" + invocation, "-n", "1",
                    "--grep=Satellite Hello received|Authenticated satellite WebSocket connected")
    event = re.sub(r"\x1b\[[0-9;]*m", "", events)
    device = cfg["satellite"]["device_id"]
    require("Satellite Hello received" in event and "peer_addr=" + peer in event.split()
            and "device_id=" + device in event.split(), "current satellite hello not verified")
    audio = output("/bin/bash", "-ec",
                   '. "$1/env.sh"; pactl get-default-source; pactl get-default-sink',
                   "_", str(ROOT))
    require(audio.splitlines() == ["dotdot_mic", "dotdot_spk_sink"], "virtual audio mismatch")
    require(prop(BRIDGE, "InvocationID") == invocation, "bridge changed, rerun check")
    return device, invocation


def call_summary(event):
    if not event:
        return "No call recorded since bridge start. Login unverified.", 0
    msg = event["MESSAGE"]
    if isinstance(msg, list):
        msg = bytes(msg).decode("utf-8", "replace")
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    stamp = datetime.fromtimestamp(int(event["__REALTIME_TIMESTAMP"]) / 1e6).astimezone()
    prefix = f"Last attempt ({stamp:%Y-%m-%d %H:%M:%S %Z}): "
    if "Voice call started" in msg:
        return prefix + "connected then. Current login unverified.", 0
    if any(s in msg.lower() for s in ("authentication required", "auth_required", "session expired")):
        return prefix + "sign in again using dotdot login.", 3
    return prefix + "failed. Check the browser call button and service logs.", 4


def user_status(cfg, with_mic):
    _, invocation = inspect(cfg)
    print("Paired speaker connected. Tunnel and virtual audio OK.")
    enabled = all(prop(unit, "UnitFileState") == "enabled" for unit in (BRIDGE, TUNNEL))
    linger = output("loginctl", "show-user", str(os.getuid()), "-p", "Linger", "--value")
    auto = enabled and linger == "yes"
    print("Bridge and tunnel enabled at boot." if auto else "Check user services and linger for start at boot.")
    result = subprocess.run(
        ["journalctl", "--user", "--no-pager", "-o", "json", "--output-fields=MESSAGE",
         "_SYSTEMD_INVOCATION_ID=" + invocation, "-n", "1",
         "--grep=Voice call started|Failed to start call"],
        timeout=8, text=True, capture_output=True)
    require(result.returncode in (0, 1) and not result.stderr.strip(), "call history unavailable")
    history = json.loads(result.stdout) if result.stdout.strip() else None
    summary, rc = call_summary(history)
    print(summary)
    if with_mic:
        mic = output("ssh", "-n", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4",
                     "biscuit", "sudo -n cat /run/biscuit-mic/status.json")
        info = json.loads(mic)
        if info["muted"]:
            print("Microphone muted.")
        elif not info["ready"] or not info["branch_ready"] or not all(info["branch_ready"].values()):
            print("Microphone not ready.")
            return rc or 5
        else:
            print("Microphone ready and unmuted.")
    return rc or (0 if auto else 6)


def check_config(cfg):
    bridge, sat = cfg["bridge"], cfg["satellite"]
    require(bridge["host"] == "127.0.0.1" and bridge["port"] == 8765
            and bridge["backend"] == "chatgpt-dot-call"
            and sat["bridge_url"] == "ws://127.0.0.1:8765/ws"
            and cfg["deploy"]["ssh_host"] == "biscuit", "unexpected endpoint or backend")
    require(all(v == bridge["backend"] for v in bridge.get("routes", {}).values()),
            "unexpected route")
    require(bool(sat["device_id"]), "empty speaker ID")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--config-only", action="store_true", help="local endpoint checks only")
    modes.add_argument("--mic", action="store_true", help="also read mic state via SSH")
    args = parser.parse_args()
    folder = ROOT / "bridge"
    cfg = tomllib.loads((folder / "config.local.toml").read_text(encoding="utf-8"))
    check_config(cfg)
    secret = folder / ".env"
    require(secret.is_file() and not secret.is_symlink()
            and secret.stat().st_uid == os.getuid() and not secret.stat().st_mode & 0o077,
            "check .env ownership and permissions")
    if args.config_only:
        print("Bridge endpoints and .env permissions OK.")
        return 0
    return user_status(cfg, args.mic)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError):
        raise SystemExit("Check incomplete. Verify local files, systemd user session and SSH.")
