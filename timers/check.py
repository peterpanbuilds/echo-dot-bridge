"""Check the original SSH tunnel or a local timer relay from ss snapshots."""


def paired(links, peer, tunnel_pid, relay_pid, unix_links) -> bool:
    """Match the bridge's TCP peer and, if relayed, both Unix socket endpoints."""
    ssh = f'("ssh",pid={tunnel_pid},'
    relay = f'("python3",pid={relay_pid},'
    clients = [row for row in links if row.split()[2:4] == [peer, "127.0.0.1:8765"]]
    if any(ssh in row for row in clients):
        return True
    if not relay_pid or not any(relay in row for row in clients):
        return False

    # ss -Hxnp state established: type recv send path inode peer_path peer_inode users
    # The SSH side can show '*' for both paths. Pair the reversed inode numbers
    # instead of assuming two independent sockets with the right owners match.
    tunnels, relays = set(), set()
    for row in unix_links:
        fields = row.split(maxsplit=7)
        if len(fields) != 8 or fields[0] != "u_str":
            continue
        path, local, _, remote, owners = fields[3:]
        if not (local.isdecimal() and remote.isdecimal()) or "0" in (local, remote):
            continue
        if ssh in owners:
            tunnels.add((local, remote))
        if relay in owners and path.endswith("/dot-timer/voice.sock"):
            relays.add((remote, local))
    return bool(tunnels & relays)
