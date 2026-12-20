"""HTTP adapter. Request bodies and response writes stay outside the state lock."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import sys

from service import Service
from validation import Problem, require


class Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def body(self):
        if "Transfer-Encoding" in self.headers:
            require(self.headers["Transfer-Encoding"].lower() == "chunked")
            require("Content-Length" not in self.headers)
            data = bytearray()
            while True:
                count = int(self.rfile.readline(4096).split(b";", 1)[0], 16)
                require(count >= 0)
                if count == 0:
                    while self.rfile.readline(4096) not in (b"\r\n", b""):
                        pass
                    return bytes(data)
                data.extend(self.rfile.read(count))
                require(self.rfile.read(2) == b"\r\n")
        lengths = self.headers.get_all("Content-Length", ["0"])
        require(len(lengths) == 1 and lengths[0].isdigit())
        return self.rfile.read(int(lengths[0]))

    def one(self, field):
        values = self.headers.get_all(field, [])
        return values[0] if len(values) == 1 else None

    def handle_api(self):
        try:
            raw = self.body()
        except (Problem, ValueError, OverflowError):
            self.close_connection = True
            raw = b""
        status, payload = self.server.service.request(
            self.command, self.path, self.one("Authorization"), self.one("Idempotency-Key"), raw)
        self.send_response(status)
        if status != 204:
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if payload:
            self.wfile.write(payload)

    do_GET = do_POST = handle_api


if __name__ == "__main__":
    sys.set_int_max_str_digits(0)
    service = Service(os.environ.get("DATABASE", "exposure.sqlite"))
    with Server(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler) as server:
        server.service = service
        server.serve_forever()
