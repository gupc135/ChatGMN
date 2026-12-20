"""One local HTTP endpoint for a Windows user session."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import time
from urllib.parse import urlsplit, parse_qs
from . import desktop

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {
    "/": "index.html", "/app.js": "app.js", "/style.css": "style.css",
    "/logo.svg": "logo.svg", "/hero.svg": "hero.svg", "/favicon.ico": "heyi.ico",
    "/marked.js": "vendor/marked.umd.js", "/purify.js": "vendor/purify.min.js",
}
TYPES = {".js": "text/javascript", ".html": "text/html", ".css": "text/css", ".svg": "image/svg+xml",
         ".ico": "image/x-icon"}


class Server(ThreadingHTTPServer):
    def __init__(self, rooms):
        super().__init__(("127.0.0.1", 0), Handler)
        self.rooms = rooms
        self.host = "127.0.0.1:" + str(self.server_port)
        self.token = secrets.token_urlsafe(32)
        self.url = "http://" + self.host + "/#" + self.token
        self.last = time.monotonic()
        self.timeout = 0.5


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def respond(self, status, data, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime if mime=="image/x-icon" else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)

    def handle_request(self, write):
        s = self.server
        if self.headers.get("Host") != s.host or self.headers.get("Origin", "http://"+s.host) != "http://"+s.host:
            return self.respond(403, {})
        try:
            url = urlsplit(self.path)
            if not write and url.path in ASSETS:
                f = WEB / ASSETS[url.path]
                return self.respond(200, f.read_bytes(), TYPES[f.suffix])
            if self.headers.get("X-Room-Token") != s.token:
                return self.respond(403, {"error": "窗口已过期，请重新打开聊天室"})
            s.last = time.monotonic()
            if not write and url.path == "/api/state":
                params = parse_qs(url.query)
                rid = int(params["rid"][0]) if "rid" in params else None
                since = int(params["since"][0]) if "since" in params else None
                return self.respond(200, s.rooms.state(rid, since))
            actions = {"/api/send": s.rooms.send, "/api/stop": s.rooms.stop, "/api/room": s.rooms.create,
                       "/api/sessions": desktop.choices, "/api/bind": s.rooms.bind,
                       "/api/decision": s.rooms.decision, "/api/model": s.rooms.set_model}
            if not write or url.path not in actions:
                return self.respond(404, {})
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 150000:
                return self.respond(400, {"error": "消息格式或长度无效"})
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("请求无效")
            result = actions[url.path](**data)
            self.respond(200, {"result": result})
        except (TypeError, UnicodeError, RecursionError):
            self.respond(400, {"error": "参数无效"})
        except ValueError as e:
            self.respond(400, {"error": str(e)[:150]})
        except (ConnectionError, TimeoutError):
            pass
        except Exception:
            self.respond(500, {"error": "本地服务异常，请检查数据目录及磁盘空间"})
