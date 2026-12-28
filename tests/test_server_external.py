import os
import unittest
from unittest.mock import patch

from api.external import postgres, rest
from api.store import Fault


class ExternalTests(unittest.TestCase):
    @patch.dict(os.environ, INTEROPX_REST_HOSTS="data.example.org")
    def test_network_boundaries(self):
        for url in ["https://localhost/", "http://data.example.org", "https://data.example.org/k?a=b",
                    "https://x:y@data.example.org", "https://data.example.org:80/path"]:
            with self.assertRaises(Fault):
                rest(url)
        for address in ["127.0.0.1", "10.0.0.2", "::1", "169.254.1.1"]:
            with patch("socket.getaddrinfo", return_value=[(0,0,0,0,(address,443))]), self.assertRaises(Fault):
                rest("https://data.example.org/rows")

    def test_denies_raw_dsn(self):
        with self.assertRaises(Fault):
            postgres("postgresql://unknown")
