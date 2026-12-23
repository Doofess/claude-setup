"""A vendor's download server of the test's own, for the tests of a tool the installer takes from its vendor's release."""
import hashlib
import http.server
import threading


class Vendor:
    """served is each path to its bytes, and asked the paths asked for so far, in order."""

    def __init__(self, test):
        served, asked = self.served, self.asked = {}, []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                self.send_response(200 if self.path in served else 404)
                self.end_headers()
                self.wfile.write(served.get(self.path, b""))

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        test.addCleanup(server.server_close)
        test.addCleanup(server.shutdown)
        self.address = "http://127.0.0.1:%d" % server.server_port

    def serve(self, path, data):
        """Serve data at path; its pin, as installer/releases.py writes one."""
        self.served[path] = data
        return self.address + path, hashlib.sha256(data).hexdigest()


def repin(pc, name, pins):
    """Have the PC's installer hold these pins under that name of releases.py."""
    releases = pc.clone / "installer/releases.py"
    releases.write_text("%s\n%s = %r\n" % (releases.read_text("utf-8"), name, pins), encoding="utf-8")
