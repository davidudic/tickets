"""Smoke test that the browser actually routes sandbox requests through a proxy."""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit
import subprocess
import sys


class LocalProxy(BaseHTTPRequestHandler):
    def forward(self):
        target = urlsplit(self.path)
        if target.hostname != '127.0.0.1' or target.path not in ('/', '/account', '/queue'):
            return self.send_error(403)
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        upstream = HTTPConnection('127.0.0.1', target.port, timeout=3)
        try:
            upstream.request(self.command, target.path, body)
            response = upstream.getresponse()
            content = response.read()
            self.send_response(response.status)
            self.send_header('Content-Type', response.getheader('Content-Type'))
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.server.paths.append(target.path)
            self.wfile.write(content)
        finally:
            upstream.close()

    do_GET = do_POST = forward

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 0), LocalProxy) as proxy:
        proxy.paths = []
        Thread(target=proxy.serve_forever, daemon=True).start()
        try:
            subprocess.run([sys.executable, 'run.py', '--proxy-port', str(proxy.server_port),
                            *sys.argv[1:]], check=True, timeout=90)
            assert proxy.paths.count('/account') == 5 and proxy.paths.count('/queue') == 1
            print('Verified proxy traffic', proxy.paths)
        finally:
            proxy.shutdown()
