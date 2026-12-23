import os
import socket
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.network import gateway_hosts


class NetworkTests(unittest.TestCase):
    @patch.dict(os.environ, {"GATEWAY_LOCAL_ONLY": "0"})
    def test_active_private_interfaces_only(self):
        def address(ip):
            return SimpleNamespace(family=socket.AF_INET, address=ip)

        interfaces = {
            "LAN": [address("192.168.1.50"), address("10.0.0.10"), address("8.8.8.8")],
            "down": [address("172.20.1.2")],
        }
        with (
            patch("psutil.net_if_addrs", return_value=interfaces),
            patch(
                "psutil.net_if_stats",
                return_value={"down": SimpleNamespace(isup=False)},
            ),
        ):
            self.assertEqual(
                gateway_hosts(), ["10.0.0.10", "127.0.0.1", "192.168.1.50"]
            )
            os.environ["GATEWAY_LOCAL_ONLY"] = "1"
            self.assertEqual(gateway_hosts(), ["127.0.0.1"])
