"""Ephemeral loopback test application. No accounts or tickets are persisted."""
import json
import re
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

PAGE = """<!doctype html><meta charset=utf-8>
<form novalidate>
<label>Name <input name=name></label>
<label>Address <input name=address></label>
<label>Phone <input name=phone></label>
<label>Email <input name=email type=email></label>
<button>Create account</button></form>
<button hidden id=challenge>Sandbox challenge</button>
<button hidden id=join>Join queue</button>
<output></output>
<script>
const form = document.querySelector('form'), out = document.querySelector('output');
async function post(path, data) {
  const response = await fetch(path, {method:'POST', body:JSON.stringify(data)});
  const result = await response.json();
  out.textContent = result.status;
  return result.status;
}
form.onsubmit = async e => {
  e.preventDefault();
  if (await post('/account', Object.fromEntries(new FormData(form))) === 'created') {
    form.hidden = true;
    challenge.hidden = false;
  }
};
challenge.onclick = () => { challenge.hidden = true; join.hidden = false; };
join.onclick = () => post('/queue', {challenge:'sandbox-pass'});
</script>"""


def validate(data):
    for field in ('name', 'address'):
        if not data.get(field, '').strip():
            return field
    if not re.fullmatch(r'[0-9]{10}', data.get('phone', '')):
        return 'phone'
    if not re.fullmatch(r'[^@\s]+@example\.test', data.get('email', '')):
        return 'email'
    return 'created'


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # The runner owns structured logging.

    def reply(self, code, body, mime='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            self.reply(200, PAGE.encode(), 'text/html')
        else:
            self.reply(204, b'')

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path == '/account':
            status = validate(data)
            self.server.created = status == 'created'
            code = 201 if self.server.created else 422
        elif self.path == '/queue' and self.server.created and data.get('challenge') == 'sandbox-pass':
            code, status = 200, 'queued'
            self.server.created = False
        else:
            code, status = 403, 'denied'
        self.reply(code, json.dumps(dict(status=status)).encode())


@contextmanager
def application():
    # A separate server per attempt prevents retries from sharing state.
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.created = False
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield 'http://127.0.0.1:%d' % server.server_port
        finally:
            server.shutdown()
            thread.join()
