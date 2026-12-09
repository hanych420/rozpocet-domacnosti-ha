from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import BoundedSemaphore

import christmas
from sandbox import drop_privileges, isolate_network


API = "/api/v1/christmas"
WISH = re.compile(API + r"/wishes/([0-9]{1,15})(/image|/reservation)?")
PHOTO = re.compile(API + r"/images/([a-f0-9]{32}\.webp)")
HTML = Path(__file__).with_name("christmas.html").read_bytes()
MAX_JSON = 16 * 1024
PORT = 8127
UPLOAD = BoundedSemaphore(1)


class ChristmasServer(ThreadingHTTPServer):
    slots = BoundedSemaphore(16)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(10)
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class ChristmasHandler(BaseHTTPRequestHandler):
    server_version = "Vanoce"
    sys_version = ""

    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; img-src 'self' blob:; "
                         "connect-src 'self'; base-uri 'none'; "
                         "form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, status, payload):
        self.respond(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                     "application/json; charset=utf-8")

    def body(self, maximum):
        lengths = self.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or self.headers.get("Transfer-Encoding") is not None
                or not re.fullmatch(r"[0-9]{1,8}", lengths[0])):
            raise ValueError("Chybí platná délka požadavku.")
        length = int(lengths[0])
        if not 0 < length <= maximum:
            raise ValueError("Požadavek je prázdný nebo příliš velký.")
        body = self.rfile.read(length)
        if len(body) != length:
            raise ValueError("Požadavek nebyl nahrán celý.")
        return body

    def payload(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Nepodporovaný formát požadavku.")
        payload = json.loads(self.body(MAX_JSON).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Neplatná data požadavku.")
        return payload

    def do_GET(self):
        self.dispatch()

    do_HEAD = do_POST = do_PUT = do_DELETE = do_GET

    def dispatch(self):
        hosts = self.headers.get_all("Host", [])
        if hosts != ["vanoce.haneva.cz"]:
            self.json(404, {"error": "Stránka nenalezena."})
            return
        path = self.path.partition("?")[0]
        actor = self.headers.get("X-Christmas-User", "")
        try:
            if self.command in ("GET", "HEAD"):
                if path in ("/", "/index.html", "/vanoce", "/vanoce/"):
                    self.respond(200, HTML, "text/html; charset=utf-8")
                    return
                photo = PHOTO.fullmatch(path)
                if photo:
                    body, content_type = christmas.read_image(photo[1])
                    self.respond(200, body, content_type)
                    return
                if path == API:
                    self.json(200, christmas.state(actor))
                    return

            if self.command == "POST" and path == API + "/wishes":
                self.json(201, {"wish": christmas.save_wish(self.payload(), actor)})
                return

            match = WISH.fullmatch(path)
            if match:
                wish_id, action = int(match[1]), match[2]
                if self.command == "PUT" and action is None:
                    self.json(200, {"wish": christmas.save_wish(self.payload(), actor, wish_id)})
                    return
                if self.command == "PUT" and action == "/reservation":
                    reserve = self.payload().get("reserve", True)
                    if not isinstance(reserve, bool):
                        raise ValueError("Neplatná hodnota rezervace.")
                    self.json(200, christmas.set_reservation(wish_id, actor, reserve))
                    return
                if self.command == "POST" and action == "/image":
                    if not UPLOAD.acquire(blocking=False):
                        self.json(429, {"error": "Právě se nahrává jiná fotka. Zkus to znovu."})
                        return
                    try:
                        self.json(201, {"wish": christmas.save_wish_image(
                            wish_id, actor, "", self.body(christmas.IMAGE_MAX_BYTES)
                        )})
                    finally:
                        UPLOAD.release()
                    return
                if self.command == "DELETE" and action is None:
                    christmas.delete_wish(wish_id, actor)
                    self.json(200, {"ok": True})
                    return
            self.json(404, {"error": "Stránka nenalezena."})
        except PermissionError as exc:
            self.json(403, {"error": str(exc)})
        except (FileNotFoundError, KeyError):
            self.json(404, {"error": "Položka nenalezena."})
        except ValueError as exc:
            self.json(400, {"error": str(exc)})


def main():
    drop_privileges()
    christmas.init_db()
    with ChristmasServer(("0.0.0.0", PORT), ChristmasHandler) as server:
        isolate_network()
        print("Vánoce: síťová izolace aktivní, web naslouchá na portu 8127.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
