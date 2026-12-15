import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from dashboard.sources import checks, describe


class Answer(BaseHTTPRequestHandler):
    def do_GET(self):
        # The path is the status code to answer with: /404, /503
        self.send_response(int(self.path[1:]))
        self.end_headers()

    def log_message(self, *args):
        pass


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Answer)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def free_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]  # closed again on return: nothing listens there

    def run_check(self, timeout=2, **target):
        return checks({"targets": [{"label": "x", **target}], "timeout": timeout})[0]

    def test_tcp_up(self):
        result = self.run_check(tcp=f"127.0.0.1:{self.port}")
        self.assertTrue(result["ok"])
        self.assertIsInstance(result["ms"], int)

    def test_tcp_nothing_listening(self):
        # Normally "refused", but some sandboxes drop the attempt instead and it times out
        result = self.run_check(timeout=0.5, tcp=f"127.0.0.1:{self.free_port()}")
        self.assertFalse(result["ok"])
        self.assertIn(result["error"], ("refused", "timeout"))

    def test_short_reasons(self):
        self.assertEqual(describe(ConnectionRefusedError(111, "Connection refused")), "refused")
        self.assertEqual(describe(TimeoutError()), "timeout")
        self.assertEqual(describe(OSError(113, "No route to host")), "no route to host")

    def test_http_client_errors_mean_up(self):
        # A login page or a missing path still means the service answers
        self.assertTrue(self.run_check(http=f"http://127.0.0.1:{self.port}/401")["ok"])

    def test_http_server_errors_mean_down(self):
        result = self.run_check(http=f"http://127.0.0.1:{self.port}/502")
        self.assertEqual((result["ok"], result["error"]), (False, "HTTP 502"))

    def test_unknown_name(self):
        result = self.run_check(tcp="no-such-host.invalid:22")
        self.assertEqual((result["ok"], result["error"]), (False, "unknown name"))

    def test_keeps_order(self):
        targets = [{"label": str(i), "tcp": f"127.0.0.1:{self.port}"} for i in range(5)]
        self.assertEqual([c["label"] for c in checks({"targets": targets})], list("01234"))


if __name__ == "__main__":
    unittest.main()
