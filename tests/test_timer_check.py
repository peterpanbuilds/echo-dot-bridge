"""Pairing fixtures use the column order printed by ss with state established."""
import unittest

from timers.check import paired


PEER = "127.0.0.1:40001"
TCP = '0 0 127.0.0.1:40001 127.0.0.1:8765 users:(("python3",pid=123,fd=8))'
SSH = 'u_str 0 0 * 700 * 888 users:(("ssh",pid=46,fd=6))'
RELAY = ('u_str 0 0 /run/user/1000/dot-timer/voice.sock 888 * 700 '
         'users:(("python3",pid=123,fd=7))')


class TimerCheckTests(unittest.TestCase):
    def test_original_direct_tunnel(self):
        direct = TCP.replace("python3", "ssh").replace("pid=123", "pid=46")
        self.assertTrue(paired([direct], PEER, "46", None, []))
        self.assertFalse(paired([direct], PEER, "4", None, []))
        self.assertFalse(paired([direct], "127.0.0.1:40002", "46", None, []))

    def test_reverse_inode_pair_with_anonymous_client(self):
        self.assertTrue(paired([TCP], PEER, "46", "123", [RELAY, SSH]))
        self.assertTrue(paired([TCP], PEER, "46", "123", [SSH, RELAY]))

    def test_unrelated_links_do_not_bridge_the_gap(self):
        for rows in (
            [], [SSH], [RELAY], [SSH, SSH],
            [SSH.replace("700", "701"), RELAY],
            [SSH, RELAY.replace("888", "887")],
            [SSH, RELAY.replace("voice.sock", "voice.sock.old")],
            [SSH, RELAY.replace("dot-timer", "other")],
            [SSH, RELAY.replace("123", "1230")],
            [SSH.replace("46", "460"), RELAY],
            [SSH.replace("ssh", "sshd"), RELAY],
            [SSH, RELAY.replace("python3", "other")],
            [SSH, RELAY.replace("u_str", "u_dgr")],
            [SSH.replace("700", "0"), RELAY.replace("700", "0")],
            [SSH, "", "u_str 0 0", RELAY.split(" users:")[0]],
        ):
            with self.subTest(rows=rows):
                self.assertFalse(paired([TCP], PEER, "46", "123", rows))

    def test_unrelated_tcp_owner_or_endpoint(self):
        for link in ("", "0 0", TCP.replace("123", "1230"), TCP.replace("python3", "other"),
                     TCP.replace("40001", "40002"), TCP.replace("8765", "8766")):
            with self.subTest(link=link):
                self.assertFalse(paired([link], PEER, "46", "123", [SSH, RELAY]))
